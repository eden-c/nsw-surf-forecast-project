"""The training code, tested on invented data. No test writes a model to disk."""

from dataclasses import replace
from datetime import datetime, timedelta

import joblib
import numpy as np
import pytest

import training.__main__ as cli
from collector.reader import Slot
from collector.store import Store
from surf.openmeteo import SYDNEY, VARIABLES
from surf.spots import load_spots
from training import synthetic
from training.data import MIN_DATES, NotEnoughData, load, split
from training.features import FEATURES, features

SPOTS = load_spots()
LISTED = [s for s in SPOTS if s.surfline_url]
NOON = datetime(2026, 12, 29, 12, tzinfo=SYDNEY).timestamp()
GOOD_HOUR = {
    **dict.fromkeys(VARIABLES),
    "swell_wave_height": 1.5, "swell_wave_period": 11.0, "swell_wave_direction": 135.0,
    "wind_speed_10m": 20.0, "wind_direction_10m": 270.0,
}  # fmt: skip


@pytest.fixture(autouse=True)
def no_model_is_saved(monkeypatch):
    monkeypatch.setattr(joblib, "dump", lambda *_: pytest.fail("a model was saved"))


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    store = Store(tmp_path_factory.mktemp("synthetic"))
    synthetic.fill(store, LISTED)
    return load(store.db, SPOTS)


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "private")


def add(store, spot="manly", seen=NOON, start=NOON, label="FAIR", forecast=True, verified=True, **changes):
    """One page with one rating."""
    hours = {spot: [{**GOOD_HOUR, "time": int(start), **changes}]}
    page = store.add_page("import", spot, seen, None, store.add_forecast(seen, hours) if forecast else None)
    store.set_ratings(page, [Slot(int(start), label, "#00a03c", None, None)], verified)


# --- What the models see ----------------------------------------------------------------


def test_features_are_measured_from_the_beach():
    row = features(90, GOOD_HOUR)  # faces east, with the wind from the west
    assert tuple(row) == FEATURES
    assert row["swell_wave_angle"] == 45
    assert row["wind_onshore"] == pytest.approx(-20)
    assert row["wind_along"] == pytest.approx(0, abs=1e-9)
    assert row["secondary_swell_wave_angle"] is None
    assert features(270, GOOD_HOUR)["wind_onshore"] == pytest.approx(20)
    assert features(90, {**GOOD_HOUR, "wind_speed_10m": None}) is None


def test_each_rating_gets_the_forecast_from_its_own_run(store):
    add(store, seen=NOON - 86400, swell_wave_height=1.0)
    add(store, seen=NOON - 3600, swell_wave_height=2.0)
    assert load(store.db, SPOTS).x[:, FEATURES.index("swell_wave_height")].tolist() == [1.0, 2.0]


def test_gaps_reach_the_models_as_gaps_not_zeros(store):
    add(store)
    assert np.isnan(load(store.db, SPOTS).x[0, FEATURES.index("secondary_swell_wave_height")])


@pytest.mark.parametrize(
    "label, green",
    [("POOR", False), ("POOR TO FAIR", False), ("FAIR", True), ("FAIR TO GOOD", True), ("GOOD", True), ("EPIC", True)],
)
def test_green_means_fair_or_better(store, label, green):
    add(store, label=label)
    assert load(store.db, SPOTS).green.tolist() == [green]


def test_unusable_ratings_are_left_out(store, capsys):
    add(store)
    add(store, seen=NOON - 60, verified=False)
    add(store, seen=NOON - 120, forecast=False)
    add(store, seen=NOON - 180, wind_speed_10m=None)
    add(store, seen=NOON - 240, spot="a-spot-since-removed")
    assert len(load(store.db, SPOTS).green) == 1
    assert "Left out 1 ratings from the untested page reader" in capsys.readouterr().out


# --- Splitting by collection date -------------------------------------------------------


def test_the_split_is_by_collection_date_and_shares_no_hours(data):
    learn, test = split(data)
    assert data.collected[learn].max() < data.collected[test].min()
    assert len(np.unique(data.collected[test])) == len(np.unique(data.collected)) / 4
    assert not set(data.start[learn]) & set(data.start[test])
    assert data.daylight[test].all()


def test_nothing_inside_the_models_splits_rows_at_random():
    assert cli.MODELS["boosting"]().early_stopping is False


def test_models_gain_nothing_from_hours_they_could_have_seen_before(data):
    """Every hour gets a random label, the same on each date it was collected.

    There is nothing to learn, so a good score could only come from the same hour being on
    both sides. The second half shows this test would notice.
    """
    beach = data.x[:, FEATURES.index("swell_wave_angle")]  # differs by beach, and stays the same across dates
    lottery = np.random.default_rng(1)
    label = {hour: lottery.random() < 0.3 for hour in sorted(set(zip(data.start, beach, strict=True)))}
    random = replace(data, green=np.array([label[hour] for hour in zip(data.start, beach, strict=True)]))
    learn, test = split(random)
    chance = random.green[test].mean()
    assert cli.compare(random, learn, test)["boosting"][0] < chance + 0.1

    earlier_dates = random.collected < random.collected[test].min()
    assert cli.compare(random, earlier_dates, test)["boosting"][0] > chance + 0.3


@pytest.mark.parametrize("dates, reason", [(MIN_DATES - 1, "at least 8"), (MIN_DATES, "both green and not-green")])
def test_too_little_data_is_refused(store, dates, reason):
    for n in range(dates):
        add(store, seen=NOON - 86400 * n)
    with pytest.raises(NotEnoughData, match=reason):
        split(load(store.db, SPOTS))


# --- Results ----------------------------------------------------------------------------


def test_precision_and_recall_match_a_count_by_hand(data):
    learn, test = split(data)
    results = cli.compare(data, learn, test)
    truth = data.green[test]
    assert results["baseline"] == (pytest.approx(truth.mean()), 1.0, test.sum())
    said = data.x[test, FEATURES.index("rough_score")] >= 60
    right = (said & truth).sum()
    assert results["rough estimate"] == (pytest.approx(right / said.sum()), pytest.approx(right / truth.sum()), said.sum())


def test_both_models_learn_something(data):
    results = cli.compare(data, *split(data))
    for name in ("logistic", "boosting"):
        assert results[name][0] > results["baseline"][0] + 0.2, name


def test_a_variable_that_never_came_back_is_harmless(data):
    learn, test = split(data)
    x = data.x.copy()
    x[:, FEATURES.index("sea_level")] = np.nan
    x[learn, FEATURES.index("wind_gusts")] = np.nan  # this one only turns up later
    results = cli.compare(replace(data, x=x), learn, test)
    assert results["boosting"][0] > results["baseline"][0] + 0.2


# --- Never saving a model from synthetic data -------------------------------------------


def test_a_model_from_synthetic_data_cannot_be_saved(data, tmp_path):
    assert data.synthetic
    with pytest.raises(ValueError, match="never saved"):
        cli.save(data, "boosting", tmp_path / "models" / "green.joblib")
    assert list(tmp_path.iterdir()) == []


def test_one_synthetic_page_is_enough_to_block_saving(store):
    add(store)
    assert load(store.db, SPOTS).synthetic is False
    synthetic.fill(store, LISTED, dates=1)
    assert load(store.db, SPOTS).synthetic is True


def test_a_saved_model_is_trained_on_every_date(data, tmp_path, monkeypatch):
    """The file itself is never written here, because this data is invented."""
    saved = {}
    monkeypatch.setattr(joblib, "dump", lambda content, path: saved.update(content, path=path))
    cli.save(replace(data, synthetic=False), "logistic", tmp_path / "models" / "green.joblib")
    assert saved["path"] == tmp_path / "models" / "green.joblib"
    assert saved["features"] == FEATURES
    assert len(saved["collected"]) == 24
    assert saved["model"].predict(data.x).shape == data.green.shape


def test_the_synthetic_run_says_so_first(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["training", "--synthetic"])
    cli.main()
    out = capsys.readouterr().out
    assert out.startswith("SYNTHETIC DATA.")
    assert "precision" in out and "recall" in out
    monkeypatch.setattr("sys.argv", ["training", "--synthetic", "--save", "boosting"])
    with pytest.raises(SystemExit):
        cli.main()


def test_running_it_on_collected_ratings(store, monkeypatch, capsys, tmp_path):
    monkeypatch.setattr("sys.argv", ["training"])
    monkeypatch.setattr(cli, "PRIVATE", tmp_path / "nothing-here")
    with pytest.raises(SystemExit, match="no ratings yet"):
        cli.main()

    monkeypatch.setattr(cli, "PRIVATE", store.folder)
    monkeypatch.setattr(cli, "Store", lambda: store)
    add(store)
    with pytest.raises(SystemExit, match="Can't train yet. Ratings were collected on 1 dates"):
        cli.main()

    for n in range(1, 12):
        earlier = NOON - 86400 * n
        add(store, seen=earlier, start=earlier, label="FAIR" if n % 2 else "POOR")
    cli.main()
    out = capsys.readouterr().out
    assert "SYNTHETIC" not in out
    assert "green FAIR          #00a03c" in out
    assert "Learned from 9 collection dates, 2026-12-18 to 2026-12-26" in out


def test_synthetic_pages_are_seven_in_the_morning_sydney_time(store):
    synthetic.fill(store, LISTED[:1], dates=40)  # crosses the start of daylight saving
    times = [datetime.fromtimestamp(p["seen_at"], SYDNEY) for p in store.pages()]
    assert {t.hour for t in times} == {7}
    assert times[-1] - times[0] == timedelta(days=39)

import argparse
import tempfile
from pathlib import Path

import joblib
import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import precision_score, recall_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from collector.store import PRIVATE, Store
from surf.score import GREEN_AT
from surf.spots import ROOT, load_spots
from training import synthetic
from training.data import GREEN, Data, NotEnoughData, load, split
from training.features import FEATURES

SAVED = ROOT / "models" / "green.joblib"  # git ignores this folder

MODELS = {
    # Says green every time, so its precision is simply how often it is green. Anything useful must beat that.
    "baseline": lambda: DummyClassifier(strategy="constant", constant=True),
    "logistic": lambda: make_pipeline(
        SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler(), LogisticRegression(max_iter=1000)
    ),
    # Early stopping is off because it would hold out rows at random. This model copes with gaps by itself.
    "boosting": lambda: HistGradientBoostingClassifier(early_stopping=False, random_state=0),
}


def train(name: str, x: np.ndarray, green: np.ndarray):
    """Fit one model. A column with no values at all becomes zeros, because scikit-learn 1.9 crashes on one."""
    return MODELS[name]().fit(np.where(np.isnan(x).all(axis=0), 0, x), green)


def compare(data: Data, learn: np.ndarray, test: np.ndarray) -> dict[str, tuple[float, float, int]]:
    """Precision, recall and the number of slots called green, for each way of deciding."""
    calls = {"rough estimate": data.x[test, FEATURES.index("rough_score")] >= GREEN_AT}
    for name in MODELS:
        calls[name] = train(name, data.x[learn], data.green[learn]).predict(data.x[test])
    truth = data.green[test]
    return {
        name: (precision_score(truth, said, zero_division=np.nan), recall_score(truth, said), int(said.sum()))
        for name, said in calls.items()
    }


def report(data: Data) -> None:
    if data.synthetic:
        print("SYNTHETIC DATA. These numbers only show that the code runs. They say nothing about real surf.\n")
    print("What counts as green:")
    for (label, colour), slots in data.labels.most_common():
        print(f"  {'green' if label in GREEN else 'not':<6}{label:<14}{colour or 'no colour':<11}{slots:>7} slots")
    learn, test = split(data)
    for word, rows in (("Learned from", learn), ("Tested on", test)):
        dates = np.unique(data.collected[rows])
        print(f"{word} {len(dates)} collection dates, {dates[0]} to {dates[-1]}: "
              f"{rows.sum()} slots, {data.green[rows].mean():.0%} green.")
    print(f"\n{'':<20}{'precision':>10}{'recall':>9}{'called green':>14}")
    for name, (precision, recall, called) in compare(data, learn, test).items():
        print(f"{name:<20}{'-' if np.isnan(precision) else f'{precision:.0%}':>10}{recall:>9.0%}{called:>14}")
    print("\nPrecision: of the slots it called green, how many were.\nRecall: of the green slots, how many it found.")


def save(data: Data, name: str, path: Path = SAVED) -> None:
    """Train one model on every date and save it. Refuses if any of the data is synthetic."""
    if data.synthetic:
        raise ValueError("A model trained on synthetic data is never saved.")
    path.parent.mkdir(exist_ok=True)
    dates = [str(d) for d in np.unique(data.collected)]
    joblib.dump({"model": train(name, data.x, data.green), "features": FEATURES, "green_means": GREEN, "collected": dates}, path)
    print(f"\nSaved {name}, trained on all {len(dates)} dates, in {path}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m training", description="Learn which hours are rated green.")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--synthetic", action="store_true", help="try the code on invented data; never saves a model")
    choice.add_argument("--save", choices=("logistic", "boosting"), help="also train this model on every date and save it")
    args = parser.parse_args()
    spots = load_spots()

    if args.synthetic:
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder))
            synthetic.fill(store, [s for s in spots if s.surfline_url])
            report(load(store.db, spots))
            store.db.close()
        return
    if not (PRIVATE / "surf.db").exists():
        raise SystemExit("There are no ratings yet. Collect some first: see README.md.")
    try:
        data = load(Store().db, spots)
        report(data)
    except NotEnoughData as problem:
        raise SystemExit(f"Can't train yet. {problem}") from problem
    if args.save:
        save(data, args.save)


if __name__ == "__main__":
    main()

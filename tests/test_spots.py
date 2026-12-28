import pytest
import yaml

from surf.spots import load_spots

KNOWN_URLS = {
    "narrabeen": "https://www.surfline.com/surf-report/narrabeen/5842041f4e65fad6a7708bfc",
    "curl-curl": "https://www.surfline.com/surf-report/curl-curl/5842041f4e65fad6a7708bfb",
    "manly": "https://www.surfline.com/surf-report/manly-north-steyne/5d7ac1f48b90df000129e6ca",
}


def test_about_25_spots_listed_north_to_south():
    spots = load_spots()
    assert 23 <= len(spots) <= 27
    assert [s.lat for s in spots] == sorted((s.lat for s in spots), reverse=True)
    assert spots[0].region == "Newcastle"
    assert spots[-1].name == "North Wollongong"


def test_only_the_three_known_surfline_urls_are_filled_in():
    assert {s.id: s.surfline_url for s in load_spots() if s.surfline_url} == KNOWN_URLS


def test_every_spot_faces_the_sea():
    # The whole stretch looks out to the Tasman Sea, so nothing should face north or west.
    for spot in load_spots():
        assert 45 <= spot.faces <= 200, spot.name


@pytest.mark.parametrize(
    "change, message",
    [
        ({"lat": 33.8}, "lat 33.8"),
        ({"lat": 151.2, "lon": -33.8}, "lat 151.2"),
        ({"faces": 360}, "faces must be"),
        ({"surfline_url": "https://example.com/x"}, "surfline_url must start with"),
        ({"check": {"vibe": "off"}}, "check can only hold"),
    ],
)
def test_bad_entries_are_refused_with_a_clear_reason(tmp_path, change, message):
    row = {"id": "x", "name": "X", "region": "R", "lat": -33.8, "lon": 151.2, "faces": 90, "surfline_url": None}
    path = tmp_path / "spots.yaml"
    path.write_text(yaml.safe_dump([{**row, **change}]))
    with pytest.raises(ValueError, match=message):
        load_spots(path)


def test_repeated_ids_are_refused(tmp_path):
    row = {"id": "x", "name": "X", "region": "R", "lat": -33.8, "lon": 151.2, "faces": 90, "surfline_url": None}
    path = tmp_path / "spots.yaml"
    path.write_text(yaml.safe_dump([row, row]))
    with pytest.raises(ValueError, match="more than once"):
        load_spots(path)

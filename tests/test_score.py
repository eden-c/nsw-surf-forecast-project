import random

import pytest

from surf.score import angle_between, rough_score

CURL_CURL, MANLY = 125, 90
WESTERLY, NORTH_EASTERLY, SOUTHERLY = 280, 45, 180


def hour(height=1.5, period=10, direction=150, wind=8, wind_from=WESTERLY, second=(None, None, None)):
    return {
        "swell_wave_height": height,
        "swell_wave_period": period,
        "swell_wave_direction": direction,
        "secondary_swell_wave_height": second[0],
        "secondary_swell_wave_period": second[1],
        "secondary_swell_wave_direction": second[2],
        "wind_speed_10m": wind,
        "wind_direction_10m": wind_from,
    }


@pytest.mark.parametrize(
    "why, faces, conditions, green",
    [
        ("solid swell, light offshore wind", CURL_CURL, hour(), True),
        ("same swell, afternoon sea breeze", CURL_CURL, hour(wind=26, wind_from=NORTH_EASTERLY), False),
        ("same swell, strong southerly", CURL_CURL, hour(wind=38, wind_from=SOUTHERLY), False),
        ("light onshore wind is fine", CURL_CURL, hour(wind=6, wind_from=110), True),
        ("nearly flat", CURL_CURL, hour(height=0.5), False),
        ("short, weak wind swell", CURL_CURL, hour(period=6), False),
        # Periods are averages: 7.3 seconds here is about 9 on a surf site.
        ("ordinary swell on a clean morning", CURL_CURL, hour(height=1.6, period=7.3), True),
        ("small summer wind swell on a clean morning", CURL_CURL, hour(height=0.9, period=5.5, direction=70), False),
        ("huge swell on an open beach", CURL_CURL, hour(height=4.5, period=13), False),
        ("small south swell misses a beach facing east", MANLY, hour(height=1.1, direction=175), False),
        ("big south swell suits a beach facing east", MANLY, hour(height=3.2, period=12, direction=170), True),
        ("the same swell is too big where it hits square on", 165, hour(height=3.2, period=12, direction=170), False),
    ],
)
def test_common_sense_cases(why, faces, conditions, green):
    assert rough_score(faces, conditions).green is green, why


def test_swell_from_behind_the_beach_scores_nothing():
    assert rough_score(MANLY, hour(direction=270)).score == 0


def test_the_second_swell_is_used_and_shown_when_it_matters_more():
    rating = rough_score(MANLY, hour(height=0.8, direction=185, second=(1.4, 10, 80)))
    assert rating.green
    assert (rating.swell_height, rating.swell_period, rating.swell_direction) == (1.4, 10, 80)


def test_a_huge_main_swell_is_not_hidden_by_a_tidy_second_one():
    assert not rough_score(CURL_CURL, hour(height=5, direction=130, second=(1.4, 11, 120))).green


@pytest.mark.parametrize("wind_from, effect", [(305, "offshore"), (350, "offshore"), (215, "cross-shore"), (125, "onshore"), (80, "onshore")])
def test_wind_effect_words(wind_from, effect):
    assert rough_score(CURL_CURL, hour(wind_from=wind_from)).wind_effect == effect


@pytest.mark.parametrize("gap", ["wind_speed_10m", "wind_direction_10m", "swell_wave_height", "swell_wave_period", "swell_wave_direction"])
def test_missing_data_gives_no_score_rather_than_a_guess(gap):
    assert rough_score(CURL_CURL, {**hour(), gap: None}) is None


def test_one_complete_swell_is_enough():
    assert rough_score(CURL_CURL, {**hour(second=(1.4, 10, 130)), "swell_wave_period": None}).swell_height == 1.4


def test_angles_wrap_around_north():
    assert angle_between(350, 10) == 20
    assert angle_between(10, 350) == 20
    assert angle_between(90, 270) == 180
    assert angle_between(45, 180 + 270) == 45


def test_any_weather_gives_a_score_from_0_to_100_and_more_sea_wind_never_helps():
    rng = random.Random(1)
    for _ in range(3000):
        faces = rng.uniform(0, 360)
        row = hour(rng.uniform(0, 9), rng.uniform(0, 20), rng.uniform(0, 360), rng.uniform(0, 90), rng.uniform(0, 360),
                   (rng.uniform(0, 5), rng.uniform(0, 20), rng.uniform(0, 360)))
        assert 0 <= rough_score(faces, row).score <= 100
        calm = {**row, "wind_direction_10m": faces, "wind_speed_10m": 10}
        windy = {**calm, "wind_speed_10m": 25}
        assert rough_score(faces, windy).score <= rough_score(faces, calm).score

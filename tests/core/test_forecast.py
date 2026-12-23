"""specs/weather-forecast: forecast change over the next hours."""

import pytest

from core.forecast import Forecast

H = 3600.0


def fc(values, start=0.0, fetched=0.0):
    f = Forecast()
    f.set([(start + i * H, v) for i, v in enumerate(values)], fetched)
    return f


def test_cold_front():
    assert fc([5, 3, 1, -1]).change(0, 2) == pytest.approx(-2.0)
    assert fc([5, 3, 1, -1]).change(0.5 * H, 2) == pytest.approx(-2.0)


def test_steady_biased_forecast_changes_nothing():
    assert fc([8, 8, 8, 8]).change(0, 2) == 0.0


def test_first_point_in_the_next_hour():
    assert fc([5, 5, 5], start=0.5 * H).change(0, 2) == 0.0


@pytest.mark.parametrize(
    ("forecast", "now", "hours"),
    [(Forecast(), 0, 2), (fc([5, 3, 1]), 0, 0), (fc([5, 3, 1]), 2.5 * H, 2), (fc([5] * 9), 3.1 * H, 2)],
    ids=["none", "off", "all in the past", "too old"],
)
def test_not_usable(forecast, now, hours):
    assert forecast.change(now, hours) is None

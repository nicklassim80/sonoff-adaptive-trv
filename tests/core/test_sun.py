"""specs/sun-forecast: less heating ahead of sunny hours."""

from core.regulation import RegulationSettings, Regulator
from core.sun import SunForecast, SunHold, SunSettings, strength

H = 3600.0
ON = SunSettings(enabled=True)


def clear_from(hour: int, until: int = 24) -> SunForecast:
    sun = SunForecast()
    sun.set([(h * H, 1.0 if hour <= h < until else 0.0) for h in range(24)], 0.0)
    return sun


def test_strength():
    assert strength(0, 30) == 1.0 and strength(100, 30) == 0.0 and strength(0, -5) == 0.0
    assert abs(strength(50, 5) - 0.25) < 1e-9


def test_starts_three_hours_ahead_and_ends_an_hour_into_the_sun():
    sun = clear_from(10)
    rise = lambda h: sun.rise(h * H, 3, max_age_s=1e9)  # noqa: E731
    assert rise(5.9) == 0.0 and rise(7) == 1.0 and rise(10) == 1.0
    assert rise(11) == 0.0 and rise(15) == 0.0


def test_new_forecast_keeps_what_shone():
    sun = clear_from(10)
    sun.set([(h * H, 1.0) for h in range(11, 24)], 10.6 * H)  # starts after the sun came out
    assert sun.rise(10.6 * H, 3) > 0.3
    assert sun.rise(12 * H, 3) == 0.0


def test_no_or_old_forecast_changes_nothing():
    assert SunForecast().rise(0.0, 3) == 0.0
    assert clear_from(5).rise(4 * H, 3) == 0.0  # fetched 4 hours ago


def test_little_sun_is_ignored():
    sun = SunForecast()
    sun.set([(0.0, 0.0), (H, 0.05), (2 * H, 0.05)], 0.0)
    assert sun.rise(0.0, 3) == 0.0


def test_partly_cloudy_takes_off_less():
    assert SunHold().reduction(21.0, 21.0, 0.5, ON) == 15.0
    assert SunHold().reduction(21.0, 21.0, 1.0, SunSettings()) == 0.0


def test_too_cold_heats_until_halfway_back():
    hold = SunHold()
    assert hold.reduction(20.1, 21.0, 1.0, ON) == 30.0
    assert hold.reduction(20.0, 21.0, 1.0, ON) == 0.0
    assert hold.reduction(20.4, 21.0, 1.0, ON) == 0.0
    assert hold.reduction(20.5, 21.0, 1.0, ON) == 30.0


def test_integral_does_not_make_up_for_the_sun():
    s = RegulationSettings()
    reg = Regulator(integral=50.0)
    assert reg.update(0.0, 21.0, 21.0, None, s, sun=30.0) == 20.0
    for i in range(1, 25):
        reg.update(i * 300.0, 20.5, 21.0, None, s, sun=30.0)
    assert reg.integral == 50.0 and reg.sun_part == 30.0
    reg.update(25 * 300.0, 20.5, 21.0, None, s)
    assert reg.integral > 50.0 and reg.sun_part == 0.0


def test_held_demand_also_falls():
    s = RegulationSettings()
    reg = Regulator(integral=50.0)
    reg.update(0.0, 21.0, 21.0, None, s)
    assert reg.update(300.0, 21.0, 21.0, None, s, sun=30.0) == 20.0 and reg.held
    assert reg.update(600.0, 21.0, 21.0, None, s) == 50.0

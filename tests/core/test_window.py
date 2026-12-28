"""Open window detection (spec: room-regulation, Open window)."""

from core.window import ENDED, OPENED, WARMER, WindowDetector, WindowSettings

ON = WindowSettings(enabled=True)


def feed(d, start, temps, settings=ON):
    return [d.tick((start + i) * 60, t, settings) for i, t in enumerate(temps)]


def test_fast_drop_pauses_then_ends():
    d = WindowDetector()
    assert feed(d, 0, [21.0, 20.7, 20.3, 20.0]) == [None, None, None, OPENED]
    assert d.open and abs(d.drop - 1.0) < 1e-6
    assert feed(d, 4, [19.0] * 29) == [None] * 29
    assert d.tick(33 * 60, 19.0, ON) == ENDED and not d.open
    assert feed(d, 34, [19.0] * 20) == [None] * 20  # no longer falling
    assert OPENED in feed(d, 54, [18.5, 18.0])  # still falling: a new pause


def test_slow_drop_is_no_window():
    d = WindowDetector()
    assert set(feed(d, 0, [21 - i / 60 for i in range(180)])) == {None}


def test_sensor_gap_is_no_drop():
    d = WindowDetector()
    assert feed(d, 0, [21.0, None, 19.0]) == [None] * 3


def test_switched_off():
    d = WindowDetector()
    off = WindowSettings(enabled=False)
    assert set(feed(d, 0, [21.0, 18.0], off)) == {None}
    feed(d, 2, [21.0, 19.0])
    assert d.open and d.tick(300, 19.0, off) == ENDED


def test_rise_ends_the_pause_early():
    """Scenario: Window closed again."""
    d = WindowDetector()
    assert feed(d, 0, [20.0, 19.0, 18.0, 18.3, None, 18.4, 18.5])[1:] == [OPENED, None, None, None, None, WARMER]
    assert not d.open and feed(d, 7, [18.5, 18.6]) == [None, None]


def test_rise_can_be_switched_off():
    d = WindowDetector()
    whole = WindowSettings(enabled=True, rise_k=0)
    assert feed(d, 0, [20.0, 19.0, 21.0], whole) == [None, OPENED, None] and d.open

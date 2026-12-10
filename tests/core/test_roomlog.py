"""specs/room-regulation: Four-hour room log."""

from core.roomlog import RoomLog


def test_cycle_and_event_lines_trimmed_after_4h():
    log = RoomLog()
    log.cycle(0.0, {"room": 20.0})
    log.event(60.0, "preset comfort")
    log.cycle(4 * 3600.0 + 30, {"room": 21.0})
    assert [line["kind"] for line in log.lines] == ["event", "cycle"]
    assert log.last_cycle()["room"] == 21.0


def test_roundtrip():
    log = RoomLog()
    log.event(1.0, "x", "TRV A")
    assert RoomLog.from_dict(log.to_dict()).lines == log.lines

"""specs/crack-point-learning: Raw onboard temperature as the only cracking signal."""

from core.onboard import OnboardReading, is_external_sensor, raw_onboard


def test_calibration_offset_set_on_the_trv():
    # TRV reports 22.0 °C with offset -4.0 K -> raw 26.0 °C
    assert raw_onboard(22.0, -4.0) == 26.0


def test_no_offset():
    assert raw_onboard(24.5, None) == 24.5
    assert raw_onboard(None, 1.0) is None


def test_external_sensor_selected():
    reading = OnboardReading.from_states(21.0, 0.0, "external")
    assert reading.external is True
    assert reading.usable is False


def test_internal_and_unknown_selection():
    assert is_external_sensor("internal") is False
    assert is_external_sensor("Internal") is False
    assert is_external_sensor(None) is False
    assert is_external_sensor("unavailable") is False
    assert is_external_sensor("external 2") is True


def test_sensor_names_of_newer_trv_models():
    assert is_external_sensor("local_temperature") is False
    assert is_external_sensor("remote_source_offline") is False
    assert is_external_sensor("remote_temperature") is True


def test_offset_recorded_for_change_detection():
    a = OnboardReading.from_states(22.0, -1.0, "internal")
    b = OnboardReading.from_states(22.0, -2.0, "internal")
    assert a.offset != b.offset
    assert a.usable and b.usable

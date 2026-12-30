"""specs/valve-command-mapping: band, mapping, write pair, write suppression."""

import pytest

from core.mapping import Band, WriteGate, apply_cap, map_demand, valve_pair


# Requirement: Control band definition
def test_default_band_crack_21():
    band = Band(21, open_span=2)
    assert band.closed == 20
    assert band.full == 23


def test_band_clamped_at_zero():
    assert Band(0, closed_offset=1, open_span=2).closed == 0


def test_band_clamped_at_100():
    assert Band(99, open_span=2).full == 100


# Requirement: Demand to opening mapping
@pytest.mark.parametrize("demand,expected", [(0, 20), (10, 21), (50, 22), (90, 23)])
def test_mapping_crack_21(demand, expected):
    assert map_demand(demand, Band(21, open_span=2)) == expected


def test_smallest_demand_opens_valve():
    band = Band(21, open_span=2)
    assert map_demand(0, band) == band.closed
    assert map_demand(1, band) == 21


def test_equal_width_steps_and_monotonic():
    band = Band(21, open_span=2)
    openings = [map_demand(d, band) for d in range(1, 101)]
    assert openings == sorted(openings)
    assert openings.count(21) == 33
    assert openings.count(22) == 33
    assert openings.count(23) == 34
    assert map_demand(100, band) == 23
    assert map_demand(150, band) == 23
    assert map_demand(None, band) == 20


def test_crack_change_with_steady_demand():
    assert map_demand(50, Band(21, open_span=2)) == 22
    assert map_demand(50, Band(22, open_span=2)) == 23


def test_cap_applies():
    assert apply_cap(23, None) == 23
    assert apply_cap(23, 21) == 21
    assert apply_cap(20, 22) == 20


# Requirement: Opening and closing degrees written together
def test_write_pair():
    assert valve_pair(22) == (22, 78)


# Requirement: Redundant write suppression
def test_no_write_when_trv_matches():
    gate = WriteGate()
    assert gate.should_write(21, reported_opening=21, reported_closing=79, now=0) is False


def test_write_when_closing_differs():
    gate = WriteGate()
    assert gate.should_write(21, reported_opening=21, reported_closing=100, now=0) is True


def test_retry_once_per_interval_when_trv_differs():
    gate = WriteGate(retry_interval_s=300)
    assert gate.should_write(22, 21, 79, now=0) is True
    gate.mark_written(22, now=0)
    assert gate.should_write(22, 21, 79, now=120) is False
    assert gate.should_write(22, 21, 79, now=300) is True


def test_new_intended_value_writes_immediately():
    gate = WriteGate(retry_interval_s=300)
    gate.mark_written(22, now=0)
    assert gate.should_write(23, 22, 78, now=10) is True


def test_default_band_is_one_percent_wide():
    band = Band(10)
    assert (band.closed, band.full) == (9, 11)
    assert [map_demand(d, band) for d in (0, 1, 49, 51, 100)] == [9, 10, 10, 11, 11]

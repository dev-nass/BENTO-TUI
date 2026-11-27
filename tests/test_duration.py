"""Unit tests for duration parsing, clock formatting, and Reverse break tiers."""

import pytest

from bentotui.duration import (
    compute_earned_break,
    format_clock,
    format_hhmm_input,
    format_human_minutes,
    next_break_tier,
    parse_duration_minutes,
)
from bentotui.models import DEFAULT_REVERSE_TIERS


def test_parse_duration_formats():
    assert parse_duration_minutes("25") == 25
    assert parse_duration_minutes("90m") == 90
    assert parse_duration_minutes("2h") == 120
    assert parse_duration_minutes("1h30m") == 90
    assert parse_duration_minutes("1h 15m") == 75
    assert parse_duration_minutes("1.5h") == 90
    assert parse_duration_minutes("01:30") == 90
    assert parse_duration_minutes("4", default_unit="h") == 240
    assert parse_duration_minutes("4.5", default_unit="h") == 270
    assert parse_duration_minutes("90m", default_unit="h") == 90


@pytest.mark.parametrize("bad", ["", "   ", "01:75", "abc", "0", "2000m"])
def test_parse_duration_rejects_invalid(bad: str):
    with pytest.raises(ValueError):
        parse_duration_minutes(bad)


def test_clock_and_human_formatting():
    assert format_clock(0) == "00:00"
    assert format_clock(1500) == "25:00"
    assert format_clock(3600) == "1:00:00"
    assert format_clock(5430) == "1:30:30"

    assert format_human_minutes(0) == "0m"
    assert format_human_minutes(45) == "45m"
    assert format_human_minutes(120) == "2h"
    assert format_human_minutes(135) == "2h 15m"
    assert format_hhmm_input(90) == "1h30m"


def test_reverse_earned_breaks():
    tiers = DEFAULT_REVERSE_TIERS
    assert compute_earned_break(4 * 60 + 59, tiers) == 0
    assert compute_earned_break(5 * 60, tiers) == 5
    assert compute_earned_break(13 * 60, tiers) == 10
    assert compute_earned_break(25 * 60, tiers) == 15
    assert compute_earned_break(40 * 60, tiers) == 20
    assert compute_earned_break(55 * 60, tiers) == 25
    assert compute_earned_break(90 * 60, tiers) == 25

    nxt = next_break_tier(10 * 60, tiers)
    assert nxt is not None and nxt.min_minutes == 13 and nxt.break_minutes == 10
    assert next_break_tier(50 * 60, tiers) is None

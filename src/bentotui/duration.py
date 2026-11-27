"""Duration parsing, clock formatting, and Reverse-mode break calculation."""

from __future__ import annotations

import re
from bentotui.models import ReverseTier

_HMS_RE = re.compile(r"^\s*(\d+)\s*:\s*(\d{1,2})\s*$")
_TOKEN_RE = re.compile(r"(\d+(?:\.\d+)?)\s*([hm])", re.IGNORECASE)


def parse_duration_minutes(raw: str, *, default_unit: str = "m", minimum: int = 1, maximum: int = 1440) -> int:
    """Parse flexible study/break duration strings into integer minutes.

    Accepted formats:
      - ``25`` (uses ``default_unit``: ``"m"`` for minutes, ``"h"`` for hours)
      - ``1.5`` when ``default_unit="h"`` -> 90 minutes
      - ``90m``, ``2h``, ``1h30m``, ``1h 15m``
      - ``1:30``, ``02:00`` (``HH:MM``)
    """
    text = raw.strip().lower()
    if not text:
        raise ValueError("Duration cannot be empty.")

    hms = _HMS_RE.match(text)
    if hms:
        hours = int(hms.group(1))
        mins = int(hms.group(2))
        if mins >= 60:
            raise ValueError("Minutes in HH:MM format must be under 60.")
        total = hours * 60 + mins
    else:
        tokens = _TOKEN_RE.findall(text)
        stripped_tokens = _TOKEN_RE.sub("", text).strip()
        if tokens and not stripped_tokens:
            total_float = 0.0
            for num_str, unit in tokens:
                val = float(num_str)
                total_float += val * 60.0 if unit.lower() == "h" else val
            total = round(total_float)
        else:
            try:
                val = float(text)
            except ValueError as exc:
                raise ValueError(
                    "Use minutes (45m), hours (2h / 1h30m), or HH:MM (1:30)."
                ) from exc
            total = round(val * 60.0) if default_unit == "h" else round(val)

    if total < minimum or total > maximum:
        raise ValueError(f"Duration must be between {minimum}m and {maximum}m.")
    return total


def format_clock(total_seconds: int) -> str:
    """Format seconds as MM:SS under 1 hour, or H:MM:SS for study-hour blocks."""
    clamped = max(0, int(total_seconds))
    hours, rem = divmod(clamped, 3600)
    minutes, seconds = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def format_human_minutes(total_minutes: int) -> str:
    """Format integer minutes into compact human-readable form like '2h 15m'."""
    mins = max(0, int(total_minutes))
    hours, rem = divmod(mins, 60)
    if hours and rem:
        return f"{hours}h {rem}m"
    if hours:
        return f"{hours}h"
    return f"{rem}m"


def format_hhmm_input(total_minutes: int) -> str:
    """Format minutes concisely for editable settings inputs."""
    mins = max(0, int(total_minutes))
    hours, rem = divmod(mins, 60)
    if hours and rem:
        return f"{hours}h{rem}m"
    if hours:
        return f"{hours}h"
    return f"{rem}m"


def compute_earned_break(worked_seconds: int, tiers: list[ReverseTier]) -> int:
    """Return earned break minutes for Reverse timer mode based on sorted tiers."""
    worked_minutes = max(0, worked_seconds) // 60
    if not tiers:
        return 0
    sorted_tiers = sorted(tiers, key=lambda t: t.min_minutes)
    if worked_minutes < sorted_tiers[0].min_minutes:
        return 0
    for tier in sorted_tiers:
        if tier.min_minutes <= worked_minutes <= tier.max_minutes:
            return tier.break_minutes
    return sorted_tiers[-1].break_minutes


def next_break_tier(worked_seconds: int, tiers: list[ReverseTier]) -> ReverseTier | None:
    """Return the next upcoming Reverse break tier threshold, if any."""
    worked_minutes = max(0, worked_seconds) // 60
    for tier in sorted(tiers, key=lambda t: t.min_minutes):
        if worked_minutes < tier.min_minutes:
            return tier
    return None

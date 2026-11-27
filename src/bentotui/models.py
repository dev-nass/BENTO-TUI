"""Core data models for Bentotui."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime


@dataclass(slots=True)
class ReverseTier:
    """Maps a range of worked minutes to an earned break duration."""

    min_minutes: int
    max_minutes: int
    break_minutes: int


DEFAULT_REVERSE_TIERS: list[ReverseTier] = [
    ReverseTier(5, 12, 5),
    ReverseTier(13, 24, 10),
    ReverseTier(25, 36, 15),
    ReverseTier(37, 48, 20),
    ReverseTier(49, 60, 25),
]


@dataclass(slots=True)
class TimerSettings:
    """Persistent user preferences for timer durations, modes, and UI."""

    work_minutes: int = 25
    short_break_minutes: int = 5
    long_break_minutes: int = 15
    long_break_interval: int = 4
    reverse_max_minutes: int = 60
    reverse_tiers: list[ReverseTier] = field(
        default_factory=lambda: [
            ReverseTier(t.min_minutes, t.max_minutes, t.break_minutes)
            for t in DEFAULT_REVERSE_TIERS
        ]
    )
    daily_goal_minutes: int = 240  # 4 hours default study target
    auto_start: bool = False
    muted: bool = False
    theme: str = "obsidian"
    timer_style: str = "classic"  # "classic" | "reverse"
    heatmap_weeks: int = 26
    show_countdown: bool = False


@dataclass(slots=True)
class Subject:
    """Study subject or course tag."""

    id: int
    name: str
    color: str
    goal_minutes: int = 0
    archived: bool = False


@dataclass(slots=True)
class SubjectTotal:
    """Aggregated focus time for a subject."""

    subject_id: int | None
    name: str
    color: str
    minutes: int
    sessions: int


@dataclass(slots=True)
class SessionRecord:
    """A single recorded study or break session."""

    id: int
    started_at: datetime
    ended_at: datetime
    duration_minutes: int
    break_minutes: int
    timer_style: str  # "classic" | "reverse" | "manual"
    subject_id: int | None
    subject_name: str
    subject_color: str
    note: str = ""


@dataclass(slots=True)
class DaySummary:
    """Aggregated study activity for a single calendar date."""

    day: date
    study_minutes: int
    break_minutes: int
    sessions: int
    subjects: dict[str, int] = field(default_factory=dict)


@dataclass(slots=True)
class CountdownItem:
    """Exam or deadline countdown card entry."""

    id: int
    title: str
    target_date: date


@dataclass(slots=True)
class StreakSummary:
    """Current and best study streak along with summary totals."""

    current_streak: int
    best_streak: int
    today_minutes: int
    today_sessions: int
    week_minutes: int
    all_time_minutes: int
    all_time_sessions: int
    active_days: int


@dataclass(slots=True)
class StudyRhythm:
    """Detailed analytics payload for the Study Rhythm view."""

    streaks: StreakSummary
    last_7_days: list[tuple[date, int]]
    weekday_averages: list[tuple[str, int]]
    hourly_totals: list[int]  # length 24, minutes started per hour
    subject_totals_today: list[SubjectTotal]
    subject_totals_week: list[SubjectTotal]
    subject_totals_all: list[SubjectTotal]
    classic_minutes: int
    reverse_minutes: int
    manual_minutes: int
    recent_sessions: list[SessionRecord]

"""Unit tests for SQLite persistence, streaks, heatmap summaries, and Study Rhythm."""

from datetime import date, datetime, time, timedelta

from pathlib import Path

from bentotui.models import ReverseTier, TimerSettings
from bentotui.storage import SQLiteStore, default_db_path, default_repo_root


def test_default_db_path_inside_repo():
    root = default_repo_root()
    db_path = default_db_path()
    assert db_path == root / "data" / "bentotui.db"
    assert (root / "pyproject.toml").is_file()


def test_settings_roundtrip():
    store = SQLiteStore(":memory:")
    custom = TimerSettings(
        work_minutes=90,
        short_break_minutes=20,
        long_break_minutes=30,
        long_break_interval=3,
        reverse_max_minutes=120,
        reverse_tiers=[ReverseTier(5, 30, 10), ReverseTier(31, 120, 25)],
        daily_goal_minutes=300,
        auto_start=True,
        muted=True,
        theme="luna",
        timer_style="reverse",
        heatmap_weeks=52,
        show_countdown=True,
    )
    store.save_settings(custom)
    loaded = store.load_settings()
    assert loaded == custom
    store.close()


def test_streaks_and_subject_filtering():
    store = SQLiteStore(":memory:")
    today = date(2026, 11, 26)
    sub_a = store.add_subject("Systems", "#FF6B35")
    sub_b = store.add_subject("Math", "#38BDF8")

    # Historical 4-day streak: Nov 10..13
    for offset in range(10, 14):
        dt = datetime.combine(date(2026, 11, offset), time(10, 0))
        store.record_session(
            started_at=dt,
            ended_at=dt + timedelta(minutes=30),
            duration_minutes=30,
            subject_id=sub_a.id,
        )

    # Active 2-day streak ending yesterday (Nov 24..25) — today still grace!
    for day_num, sub in [(24, sub_a.id), (25, sub_b.id)]:
        dt = datetime.combine(date(2026, 11, day_num), time(14, 0))
        store.record_session(
            started_at=dt,
            ended_at=dt + timedelta(minutes=60),
            duration_minutes=60,
            break_minutes=10,
            subject_id=sub,
        )

    # Break-only record shouldn't count as a study session or break streak rules
    brk_dt = datetime.combine(today, time(9, 0))
    store.record_session(
        started_at=brk_dt,
        ended_at=brk_dt + timedelta(minutes=5),
        duration_minutes=0,
        break_minutes=5,
    )

    streaks = store.get_streaks(today=today)
    assert streaks.best_streak == 4
    assert streaks.current_streak == 2
    assert streaks.today_minutes == 0
    assert streaks.today_sessions == 0

    all_days = store.get_day_summaries(date(2026, 11, 1), today)
    assert all_days[date(2026, 11, 25)].study_minutes == 60
    assert all_days[today].break_minutes == 5
    assert all_days[today].sessions == 0

    only_a = store.get_day_summaries(date(2026, 11, 1), today, subject_id=sub_a.id)
    assert date(2026, 11, 25) not in only_a
    assert only_a[date(2026, 11, 24)].study_minutes == 60

    rhythm = store.get_study_rhythm(today=today)
    assert rhythm.hourly_totals[10] == 120
    assert rhythm.hourly_totals[14] == 120
    store.close()


def test_demo_seed_idempotent():
    store = SQLiteStore(":memory:")
    store.seed_demo_data(today=date(2026, 11, 26))
    first_count = len(store.list_sessions(limit=1000))
    assert first_count > 100
    store.seed_demo_data(today=date(2026, 11, 26))
    assert len(store.list_sessions(limit=1000)) == first_count
    store.close()

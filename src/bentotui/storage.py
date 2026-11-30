"""SQLite persistence and analytics queries for Bentotui."""

from __future__ import annotations

import json
import random
import sqlite3
from collections import defaultdict
from dataclasses import asdict
from datetime import date, datetime, time, timedelta
from pathlib import Path

from bentotui.models import (
    CountdownItem,
    DaySummary,
    ReverseTier,
    SessionRecord,
    StreakSummary,
    StudyRhythm,
    Subject,
    SubjectTotal,
    TimerSettings,
)


def default_repo_root() -> Path:
    """Return the repository root containing the tracked SQLite database."""
    candidate = Path(__file__).resolve().parents[2]
    if (candidate / ".git").exists() or (candidate / "pyproject.toml").is_file():
        return candidate
    cwd = Path.cwd()
    if (cwd / ".git").exists() and (cwd / "pyproject.toml").is_file():
        return cwd
    return candidate


def default_db_path() -> Path:
    """Return the repository-local path for the SQLite database."""
    return default_repo_root() / "data" / "bentotui.db"


class SQLiteStore:
    """Local SQLite store for sessions, subjects, countdowns, and settings."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        if db_path is None:
            resolved = default_db_path()
        else:
            resolved = db_path
        self.db_path = resolved
        if str(resolved) != ":memory:":
            Path(resolved).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(resolved))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._init_schema()

    def close(self) -> None:
        self.conn.close()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS subjects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                color TEXT NOT NULL,
                goal_minutes INTEGER NOT NULL DEFAULT 0,
                archived INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                started_at TEXT NOT NULL,
                ended_at TEXT NOT NULL,
                duration_minutes INTEGER NOT NULL,
                break_minutes INTEGER NOT NULL DEFAULT 0,
                timer_style TEXT NOT NULL DEFAULT 'classic',
                subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
                note TEXT NOT NULL DEFAULT ''
            );

            CREATE INDEX IF NOT EXISTS idx_sessions_started_at ON sessions(started_at);
            CREATE INDEX IF NOT EXISTS idx_sessions_subject ON sessions(subject_id);

            CREATE TABLE IF NOT EXISTS countdowns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                target_date TEXT NOT NULL
            );
            """
        )
        self.conn.commit()

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------

    def load_settings(self) -> TimerSettings:
        row = self.conn.execute(
            "SELECT value FROM settings WHERE key = 'timer_settings'"
        ).fetchone()
        if not row:
            return TimerSettings()
        data = json.loads(row["value"])
        defaults = TimerSettings()
        tiers_raw = data.get("reverse_tiers")
        if isinstance(tiers_raw, list) and tiers_raw:
            tiers = [
                ReverseTier(
                    min_minutes=int(t["min_minutes"]),
                    max_minutes=int(t["max_minutes"]),
                    break_minutes=int(t["break_minutes"]),
                )
                for t in tiers_raw
            ]
        else:
            tiers = defaults.reverse_tiers
        return TimerSettings(
            work_minutes=int(data.get("work_minutes", defaults.work_minutes)),
            short_break_minutes=int(data.get("short_break_minutes", defaults.short_break_minutes)),
            long_break_minutes=int(data.get("long_break_minutes", defaults.long_break_minutes)),
            long_break_interval=int(data.get("long_break_interval", defaults.long_break_interval)),
            reverse_max_minutes=int(data.get("reverse_max_minutes", defaults.reverse_max_minutes)),
            reverse_tiers=tiers,
            daily_goal_minutes=int(data.get("daily_goal_minutes", defaults.daily_goal_minutes)),
            auto_start=bool(data.get("auto_start", defaults.auto_start)),
            muted=bool(data.get("muted", defaults.muted)),
            theme=str(data.get("theme", defaults.theme)),
            timer_style=str(data.get("timer_style", defaults.timer_style)),
            heatmap_weeks=int(data.get("heatmap_weeks", defaults.heatmap_weeks)),
            show_countdown=bool(data.get("show_countdown", defaults.show_countdown)),
        )

    def save_settings(self, settings: TimerSettings) -> None:
        payload = asdict(settings)
        self.conn.execute(
            """
            INSERT INTO settings (key, value) VALUES ('timer_settings', ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (json.dumps(payload),),
        )
        self.conn.commit()

    # ------------------------------------------------------------------
    # Subjects
    # ------------------------------------------------------------------

    def list_subjects(self, *, include_archived: bool = False) -> list[Subject]:
        query = "SELECT id, name, color, goal_minutes, archived FROM subjects"
        if not include_archived:
            query += " WHERE archived = 0"
        query += " ORDER BY id ASC"
        rows = self.conn.execute(query).fetchall()
        return [
            Subject(
                id=int(r["id"]),
                name=str(r["name"]),
                color=str(r["color"]),
                goal_minutes=int(r["goal_minutes"]),
                archived=bool(r["archived"]),
            )
            for r in rows
        ]

    def add_subject(self, name: str, color: str, goal_minutes: int = 0) -> Subject:
        clean = name.strip()
        if not clean:
            raise ValueError("Subject name cannot be empty.")
        cur = self.conn.execute(
            "INSERT INTO subjects (name, color, goal_minutes) VALUES (?, ?, ?)",
            (clean, color, max(0, goal_minutes)),
        )
        self.conn.commit()
        return Subject(
            id=int(cur.lastrowid),
            name=clean,
            color=color,
            goal_minutes=max(0, goal_minutes),
        )

    def delete_subject(self, subject_id: int) -> None:
        self.conn.execute("DELETE FROM subjects WHERE id = ?", (subject_id,))
        self.conn.commit()

    # ------------------------------------------------------------------
    # Countdowns
    # ------------------------------------------------------------------

    def list_countdowns(self) -> list[CountdownItem]:
        rows = self.conn.execute(
            "SELECT id, title, target_date FROM countdowns ORDER BY target_date ASC, id ASC"
        ).fetchall()
        return [
            CountdownItem(
                id=int(r["id"]),
                title=str(r["title"]),
                target_date=date.fromisoformat(str(r["target_date"])),
            )
            for r in rows
        ]

    def add_countdown(self, title: str, target_date: date) -> CountdownItem:
        clean = title.strip()
        if not clean:
            raise ValueError("Countdown title cannot be empty.")
        cur = self.conn.execute(
            "INSERT INTO countdowns (title, target_date) VALUES (?, ?)",
            (clean, target_date.isoformat()),
        )
        self.conn.commit()
        return CountdownItem(id=int(cur.lastrowid), title=clean, target_date=target_date)

    def delete_countdown(self, countdown_id: int) -> None:
        self.conn.execute("DELETE FROM countdowns WHERE id = ?", (countdown_id,))
        self.conn.commit()

    # ------------------------------------------------------------------
    # Sessions
    # ------------------------------------------------------------------

    def record_session(
        self,
        *,
        started_at: datetime,
        ended_at: datetime,
        duration_minutes: int,
        break_minutes: int = 0,
        timer_style: str = "classic",
        subject_id: int | None = None,
        note: str = "",
    ) -> int:
        cur = self.conn.execute(
            """
            INSERT INTO sessions (
                started_at, ended_at, duration_minutes, break_minutes,
                timer_style, subject_id, note
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                started_at.isoformat(timespec="seconds"),
                ended_at.isoformat(timespec="seconds"),
                max(0, int(duration_minutes)),
                max(0, int(break_minutes)),
                timer_style,
                subject_id,
                note.strip(),
            ),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def delete_session(self, session_id: int) -> None:
        self.conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        self.conn.commit()

    def list_sessions(self, *, limit: int = 100, subject_id: int | None = None) -> list[SessionRecord]:
        sql = """
            SELECT s.id, s.started_at, s.ended_at, s.duration_minutes, s.break_minutes,
                   s.timer_style, s.subject_id, s.note,
                   COALESCE(sub.name, 'General') AS subject_name,
                   COALESCE(sub.color, '#9CA3AF') AS subject_color
            FROM sessions s
            LEFT JOIN subjects sub ON sub.id = s.subject_id
        """
        params: list[object] = []
        if subject_id is not None:
            sql += " WHERE s.subject_id = ?"
            params.append(subject_id)
        sql += " ORDER BY s.started_at DESC, s.id DESC LIMIT ?"
        params.append(limit)
        rows = self.conn.execute(sql, params).fetchall()
        return [
            SessionRecord(
                id=int(r["id"]),
                started_at=datetime.fromisoformat(str(r["started_at"])),
                ended_at=datetime.fromisoformat(str(r["ended_at"])),
                duration_minutes=int(r["duration_minutes"]),
                break_minutes=int(r["break_minutes"]),
                timer_style=str(r["timer_style"]),
                subject_id=int(r["subject_id"]) if r["subject_id"] is not None else None,
                subject_name=str(r["subject_name"]),
                subject_color=str(r["subject_color"]),
                note=str(r["note"]),
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Aggregations, Streaks & Heatmap
    # ------------------------------------------------------------------

    def get_day_summaries(
        self,
        start_date: date,
        end_date: date,
        *,
        subject_id: int | None = None,
    ) -> dict[date, DaySummary]:
        sql = """
            SELECT substr(s.started_at, 1, 10) AS day_str,
                   s.duration_minutes,
                   s.break_minutes,
                   COALESCE(sub.name, 'General') AS subject_name
            FROM sessions s
            LEFT JOIN subjects sub ON sub.id = s.subject_id
            WHERE substr(s.started_at, 1, 10) >= ?
              AND substr(s.started_at, 1, 10) <= ?
        """
        params: list[object] = [start_date.isoformat(), end_date.isoformat()]
        if subject_id is not None:
            sql += " AND s.subject_id = ?"
            params.append(subject_id)

        rows = self.conn.execute(sql, params).fetchall()
        summaries: dict[date, DaySummary] = {}
        for r in rows:
            d = date.fromisoformat(str(r["day_str"]))
            if d not in summaries:
                summaries[d] = DaySummary(day=d, study_minutes=0, break_minutes=0, sessions=0)
            entry = summaries[d]
            dur = int(r["duration_minutes"])
            brk = int(r["break_minutes"])
            sub_name = str(r["subject_name"])
            entry.study_minutes += dur
            entry.break_minutes += brk
            if dur > 0:
                entry.sessions += 1
                entry.subjects[sub_name] = entry.subjects.get(sub_name, 0) + dur
        return summaries

    def get_subject_totals(
        self,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[SubjectTotal]:
        sql = """
            SELECT s.subject_id,
                   COALESCE(sub.name, 'General') AS name,
                   COALESCE(sub.color, '#9CA3AF') AS color,
                   SUM(s.duration_minutes) AS total_minutes,
                   COUNT(*) AS session_count
            FROM sessions s
            LEFT JOIN subjects sub ON sub.id = s.subject_id
            WHERE s.duration_minutes > 0
        """
        params: list[object] = []
        if start_date is not None:
            sql += " AND substr(s.started_at, 1, 10) >= ?"
            params.append(start_date.isoformat())
        if end_date is not None:
            sql += " AND substr(s.started_at, 1, 10) <= ?"
            params.append(end_date.isoformat())
        sql += " GROUP BY s.subject_id, name, color ORDER BY total_minutes DESC, name ASC"

        rows = self.conn.execute(sql, params).fetchall()
        return [
            SubjectTotal(
                subject_id=int(r["subject_id"]) if r["subject_id"] is not None else None,
                name=str(r["name"]),
                color=str(r["color"]),
                minutes=int(r["total_minutes"] or 0),
                sessions=int(r["session_count"] or 0),
            )
            for r in rows
        ]

    def get_streaks(self, *, today: date | None = None) -> StreakSummary:
        ref = today or date.today()
        rows = self.conn.execute(
            """
            SELECT substr(started_at, 1, 10) AS day_str,
                   SUM(duration_minutes) AS total_minutes,
                   COUNT(*) AS session_count
            FROM sessions
            WHERE duration_minutes > 0
            GROUP BY day_str
            ORDER BY day_str ASC
            """
        ).fetchall()

        day_totals: dict[date, tuple[int, int]] = {
            date.fromisoformat(str(r["day_str"])): (int(r["total_minutes"]), int(r["session_count"]))
            for r in rows
        }
        active_dates = sorted(day_totals.keys())

        # Best streak
        best_streak = 0
        run = 0
        prev: date | None = None
        for d in active_dates:
            if prev is not None and (d - prev).days == 1:
                run += 1
            else:
                run = 1
            best_streak = max(best_streak, run)
            prev = d

        # Current streak (grace for today if user hasn't finished a session yet today)
        current_streak = 0
        cursor = ref if ref in day_totals else ref - timedelta(days=1)
        while cursor in day_totals:
            current_streak += 1
            cursor -= timedelta(days=1)

        today_minutes, today_sessions = day_totals.get(ref, (0, 0))
        week_start = ref - timedelta(days=ref.weekday())
        week_minutes = sum(
            mins for d, (mins, _) in day_totals.items() if week_start <= d <= ref
        )
        all_time_minutes = sum(mins for mins, _ in day_totals.values())
        all_time_sessions = sum(cnt for _, cnt in day_totals.values())

        return StreakSummary(
            current_streak=current_streak,
            best_streak=best_streak,
            today_minutes=today_minutes,
            today_sessions=today_sessions,
            week_minutes=week_minutes,
            all_time_minutes=all_time_minutes,
            all_time_sessions=all_time_sessions,
            active_days=len(active_dates),
        )

    def get_study_rhythm(self, *, today: date | None = None) -> StudyRhythm:
        ref = today or date.today()
        streaks = self.get_streaks(today=ref)

        # Last 7 days
        seven_start = ref - timedelta(days=6)
        seven_map = self.get_day_summaries(seven_start, ref)
        last_7_days = [
            (seven_start + timedelta(days=i), seven_map.get(seven_start + timedelta(days=i), DaySummary(seven_start + timedelta(days=i), 0, 0, 0)).study_minutes)
            for i in range(7)
        ]

        # Weekday totals / averages across trailing 12 weeks
        window_start = ref - timedelta(days=83)
        window_map = self.get_day_summaries(window_start, ref)
        weekday_sums = [0] * 7
        weekday_counts = [0] * 7
        cur = window_start
        while cur <= ref:
            wd = cur.weekday()
            weekday_counts[wd] += 1
            if cur in window_map:
                weekday_sums[wd] += window_map[cur].study_minutes
            cur += timedelta(days=1)
        wd_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        weekday_averages = [
            (wd_names[i], round(weekday_sums[i] / max(1, weekday_counts[i])))
            for i in range(7)
        ]

        # Hourly breakdown & timer-style breakdown
        hourly_totals = [0] * 24
        style_totals: dict[str, int] = defaultdict(int)
        all_rows = self.conn.execute(
            "SELECT started_at, duration_minutes, timer_style FROM sessions WHERE duration_minutes > 0"
        ).fetchall()
        for r in all_rows:
            dt = datetime.fromisoformat(str(r["started_at"]))
            dur = int(r["duration_minutes"])
            hourly_totals[dt.hour] += dur
            style_totals[str(r["timer_style"])] += dur

        week_start = ref - timedelta(days=ref.weekday())
        return StudyRhythm(
            streaks=streaks,
            last_7_days=last_7_days,
            weekday_averages=weekday_averages,
            hourly_totals=hourly_totals,
            subject_totals_today=self.get_subject_totals(start_date=ref, end_date=ref),
            subject_totals_week=self.get_subject_totals(start_date=week_start, end_date=ref),
            subject_totals_all=self.get_subject_totals(),
            classic_minutes=style_totals["classic"],
            reverse_minutes=style_totals["reverse"],
            manual_minutes=style_totals["manual"],
            recent_sessions=self.list_sessions(limit=80),
        )

    # ------------------------------------------------------------------
    # Demo Data Seeding
    # ------------------------------------------------------------------

    def seed_demo_data(self, *, today: date | None = None, seed: int = 42) -> None:
        """Populate realistic 220-day study history for preview/visual testing."""
        ref = today or date.today()
        if self.conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] > 0:
            return

        rng = random.Random(seed)
        subjects = [
            self.add_subject("Systems Architecture", "#FF6B35", 120),
            self.add_subject("Algorithms & DSA", "#38BDF8", 90),
            self.add_subject("Linear Algebra", "#10B981", 60),
            self.add_subject("Research Reading", "#A78BFA", 45),
        ]
        self.add_countdown("Systems Midterm", ref + timedelta(days=11))
        self.add_countdown("Paper Submission", ref)
        self.add_countdown("Finals Week", ref + timedelta(days=34))

        # Generate 220 days of study rhythm, keeping an active 12-day streak up to today
        for offset in range(220, -1, -1):
            d = ref - timedelta(days=offset)
            # Keep last 12 days reliably active for a clean live streak
            if offset <= 11:
                active_prob = 1.0
            elif d.weekday() in (5, 6):
                active_prob = 0.58
            else:
                active_prob = 0.80

            if rng.random() > active_prob:
                continue

            # Ramp intensity nicely across days for realistic 5-level heatmap distribution
            if offset == 0:
                target_sessions = 3
            elif offset <= 14:
                target_sessions = rng.choice([2, 3, 4, 5])
            else:
                target_sessions = rng.choices([1, 2, 3, 4, 5], weights=[22, 28, 25, 16, 9])[0]

            study_hours = [9, 10, 14, 15, 19, 20, 21]
            for s_idx in range(target_sessions):
                hour = rng.choice(study_hours)
                minute = rng.choice([0, 15, 30, 45])
                start_dt = datetime.combine(d, time(hour=hour, minute=minute))
                style = "reverse" if rng.random() < 0.35 else "classic"
                dur = rng.choice([25, 35, 45, 50, 60]) if style == "classic" else rng.choice([32, 45, 55, 70])
                brk = 5 if dur <= 30 else (10 if dur <= 45 else 15)
                sub = rng.choices(subjects, weights=[36, 30, 20, 14])[0]
                self.record_session(
                    started_at=start_dt,
                    ended_at=start_dt + timedelta(minutes=dur),
                    duration_minutes=dur,
                    break_minutes=brk,
                    timer_style=style,
                    subject_id=sub.id,
                    note="Focused study block" if s_idx == 0 else "",
                )

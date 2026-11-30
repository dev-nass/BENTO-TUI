"""Main Bentotui Textual application and drift-free Pomodoro engine."""

from __future__ import annotations

import asyncio
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from rich.text import Text
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Static

from bentotui.alerts import send_completion_alert
from bentotui.duration import compute_earned_break, format_clock, format_human_minutes
from bentotui.git_sync import GitSyncResult, inspect_db_sync_status, sync_db_to_remote
from bentotui.icons import get_icons, set_ascii_mode
from bentotui.models import Subject, TimerSettings
from bentotui.screens.modals import (
    CountdownModal,
    HelpModal,
    ManualLogModal,
    ManualLogPayload,
    SubjectModal,
    SyncExitModal,
    ThemeModal,
)
from bentotui.screens.rhythm_screen import RhythmScreen
from bentotui.screens.settings_screen import SettingsModal
from bentotui.screens.zen_screen import ZenScreen
from bentotui.storage import SQLiteStore
from bentotui.themes import THEMES, ThemePalette, get_palette
from bentotui.widgets.heatmap_card import HeatmapCard
from bentotui.widgets.right_column import CountdownCard, StreaksGoalCard, SubjectsCard
from bentotui.widgets.timer_card import TimerCard, TimerViewState


class BentoTuiApp(App[None]):
    """Bentodoro-inspired Pomodoro timer TUI with customizable hours & heatmap."""

    CSS_PATH = "styles.tcss"
    TITLE = "Bentotui"

    BINDINGS = [
        ("space", "toggle_timer", "Start/Pause"),
        ("x", "stop_and_save", "Stop & Save"),
        ("R", "reset_timer", "Reset"),
        ("v", "toggle_style", "Classic/Reverse"),
        ("1", "preset_1", "25/5"),
        ("2", "preset_2", "50/10"),
        ("3", "preset_3", "90/20"),
        ("4", "preset_4", "2h/30m"),
        ("bracketright", "next_subject", "Next Subject"),
        ("bracketleft", "prev_subject", "Prev Subject"),
        ("z", "open_zen", "Zen Timer"),
        ("s", "open_settings", "Settings"),
        ("t", "open_theme", "Themes"),
        ("r", "open_rhythm", "Study Rhythm"),
        ("a", "open_manual_log", "Log Session"),
        ("n", "open_subjects", "Subjects"),
        ("c", "toggle_countdown", "Countdowns"),
        ("w", "cycle_heatmap_weeks", "Heatmap Span"),
        ("f", "cycle_heatmap_filter", "Filter Subject"),
        ("m", "toggle_mute", "Mute"),
        ("question_mark", "open_help", "Help"),
        ("q", "quit", "Quit"),
    ]

    def __init__(
        self,
        *,
        db_path: Path | str | None = None,
        demo: bool = False,
        ascii_icons: bool = False,
        initial_theme: str | None = None,
    ) -> None:
        super().__init__()
        set_ascii_mode(ascii_icons)
        self.demo_mode = demo
        resolved_db: Path | str | None = ":memory:" if demo and db_path is None else db_path
        self.store = SQLiteStore(resolved_db)
        if demo:
            self.store.seed_demo_data()

        self.settings: TimerSettings = self.store.load_settings()
        if initial_theme and initial_theme in THEMES:
            self.settings.theme = initial_theme

        for pal in THEMES.values():
            self.register_theme(pal.to_textual_theme())
        self.theme = get_palette(self.settings.theme).key

        # Timer engine state (drift-free monotonic tracking)
        self.phase: str = "study"  # "study" | "short_break" | "long_break"
        self.status: str = "idle"  # "idle" | "running" | "paused"
        self.cycle_index: int = 1
        self.accumulated_elapsed: float = 0.0
        self.phase_started_mono: float = 0.0
        self.wall_started_at: datetime | None = None
        self.custom_break_minutes: int | None = None  # Earned break from Reverse mode

        # Dashboard state
        self.active_subject_id: int | None = None
        self.heatmap_filter_subject_id: int | None = None
        self.selected_date: date = date.today()

    def compose(self) -> ComposeResult:
        icons = get_icons()
        with Horizontal(id="app-topbar"):
            yield Static(f"{icons.timer} BENTOTUI", id="topbar-brand")
            demo_tag = "  ·  DEMO PREVIEW" if self.demo_mode else "  ·  Local Focus Bento"
            yield Static(f"Study Hours & Activity Heatmap{demo_tag}", id="topbar-tagline")
            yield Static("", classes="flex-spacer")
            yield Button(f"{icons.palette} Theme [t]", id="top-theme-btn", classes="pill-btn")
            yield Button(f"{icons.chart} Rhythm [r]", id="top-rhythm-btn", classes="pill-btn")
            yield Button(f"{icons.gear} Settings [s]", id="top-settings-btn", classes="pill-btn")
            yield Button("? Help", id="top-help-btn", classes="pill-btn")

        with VerticalScroll(id="bento-canvas"):
            with Horizontal(id="top-bento-row"):
                yield TimerCard(id="timer-card")
                with Vertical(id="right-bento-col"):
                    yield StreaksGoalCard(id="streaks-card")
                    yield SubjectsCard(id="subjects-card")
                    yield CountdownCard(id="countdown-card")
            yield HeatmapCard(id="heatmap-card")

        yield Static("", id="app-footer")

    def on_mount(self) -> None:
        self.set_interval(0.25, self._on_tick)
        self.sync_views()

    def on_resize(self) -> None:
        self.sync_views()

    def on_unmount(self) -> None:
        self.store.close()

    # ------------------------------------------------------------------
    # Timer Calculations & State Transitions
    # ------------------------------------------------------------------

    def _palette(self) -> ThemePalette:
        return get_palette(self.settings.theme)

    def _target_seconds(self) -> int:
        if self.settings.timer_style == "reverse" and self.phase == "study":
            return max(60, self.settings.reverse_max_minutes * 60)
        if self.phase == "short_break":
            mins = self.custom_break_minutes or self.settings.short_break_minutes
            return max(60, mins * 60)
        if self.phase == "long_break":
            return max(60, self.settings.long_break_minutes * 60)
        return max(60, self.settings.work_minutes * 60)

    def _elapsed_seconds(self) -> float:
        if self.status == "running":
            return self.accumulated_elapsed + max(0.0, time.monotonic() - self.phase_started_mono)
        return self.accumulated_elapsed

    def _display_seconds(self, elapsed: float, target: int) -> int:
        if self.settings.timer_style == "reverse" and self.phase == "study":
            return min(target, int(elapsed))
        return max(0, target - int(elapsed))

    def _active_subject(self) -> Subject | None:
        if self.active_subject_id is None:
            return None
        for s in self.store.list_subjects():
            if s.id == self.active_subject_id:
                return s
        self.active_subject_id = None
        return None

    def _filter_subject(self) -> Subject | None:
        if self.heatmap_filter_subject_id is None:
            return None
        for s in self.store.list_subjects():
            if s.id == self.heatmap_filter_subject_id:
                return s
        self.heatmap_filter_subject_id = None
        return None

    def _on_tick(self) -> None:
        if self.status != "running":
            return
        elapsed = self._elapsed_seconds()
        target = self._target_seconds()
        if elapsed >= target:
            self._handle_phase_finished(target)
        else:
            self._sync_timer_only(elapsed, target)

    def _handle_phase_finished(self, target_seconds: int) -> None:
        now = datetime.now()
        started = self.wall_started_at or (now - timedelta(seconds=target_seconds))
        self.status = "idle"
        self.accumulated_elapsed = 0.0
        self.wall_started_at = None

        if self.phase == "study":
            if self.settings.timer_style == "reverse":
                worked_mins = max(1, round(target_seconds / 60))
                earned_brk = compute_earned_break(target_seconds, self.settings.reverse_tiers)
                self.store.record_session(
                    started_at=started,
                    ended_at=now,
                    duration_minutes=worked_mins,
                    break_minutes=0,
                    timer_style="reverse",
                    subject_id=self.active_subject_id,
                )
                self.custom_break_minutes = earned_brk if earned_brk > 0 else None
                next_phase = "short_break" if earned_brk > 0 else "study"
                msg = (
                    f"Max {format_human_minutes(worked_mins)} reached! Earned {earned_brk}m break."
                    if earned_brk > 0
                    else f"Recorded {format_human_minutes(worked_mins)} study session."
                )
            else:
                worked_mins = self.settings.work_minutes
                self.store.record_session(
                    started_at=started,
                    ended_at=now,
                    duration_minutes=worked_mins,
                    break_minutes=0,
                    timer_style="classic",
                    subject_id=self.active_subject_id,
                )
                self.custom_break_minutes = None
                if self.cycle_index >= self.settings.long_break_interval:
                    next_phase = "long_break"
                    msg = f"Completed {format_human_minutes(worked_mins)} focus! Time for a {self.settings.long_break_minutes}m long break."
                else:
                    next_phase = "short_break"
                    msg = f"Completed {format_human_minutes(worked_mins)} focus! Time for a {self.settings.short_break_minutes}m short break."
            self.phase = next_phase
            self._fire_alert("Bentotui — Study Complete", msg)
        else:
            break_mins = max(1, round(target_seconds / 60))
            self.store.record_session(
                started_at=started,
                ended_at=now,
                duration_minutes=0,
                break_minutes=break_mins,
                timer_style=self.settings.timer_style,
                subject_id=self.active_subject_id,
            )
            if self.phase == "long_break":
                self.cycle_index = 1
            else:
                self.cycle_index = min(self.settings.long_break_interval, self.cycle_index + 1)
            self.custom_break_minutes = None
            self.phase = "study"
            self._fire_alert("Bentotui — Break Finished", "Ready for your next study block!")

        if self.settings.auto_start:
            self.status = "running"
            self.phase_started_mono = time.monotonic()
            self.wall_started_at = datetime.now()

        self.sync_views()

    def _fire_alert(self, title: str, body: str) -> None:
        self.notify(body, title=title, timeout=6)
        if not self.settings.muted:
            self.bell()
        send_completion_alert(title, body, muted=self.settings.muted)

    # ------------------------------------------------------------------
    # View Synchronization
    # ------------------------------------------------------------------

    def _build_timer_state(self, elapsed: float | None = None, target: int | None = None) -> TimerViewState:
        el = self._elapsed_seconds() if elapsed is None else elapsed
        tg = self._target_seconds() if target is None else target
        disp = self._display_seconds(el, tg)
        compact_clock = (self.size.height or 40) < 38
        return TimerViewState(
            timer_style=self.settings.timer_style,
            phase=self.phase,
            status=self.status,
            display_seconds=disp,
            total_seconds=tg,
            elapsed_seconds=int(el),
            cycle_index=self.cycle_index,
            settings=self.settings,
            active_subject=self._active_subject(),
            palette=self._palette(),
            compact_clock=compact_clock,
        )

    def _sync_timer_only(self, elapsed: float, target: int) -> None:
        state = self._build_timer_state(elapsed, target)
        self.query_one("#timer-card", TimerCard).update_state(state)
        if isinstance(self.screen, ZenScreen):
            self.screen.update_state(state)
        self._update_window_title(state)

    def _update_window_title(self, state: TimerViewState) -> None:
        clock_str = format_clock(state.display_seconds)
        if state.status == "running":
            tag = "Break" if state.phase != "study" else "Focus"
            self.title = f"Bentotui — {tag} {clock_str}"
        elif state.status == "paused":
            self.title = f"Bentotui — Paused {clock_str}"
        else:
            self.title = "Bentotui"

    def sync_views(self) -> None:
        """Refresh every bento card and active screen from canonical store & timer state."""
        pal = self._palette()
        today = date.today()
        state = self._build_timer_state()
        self.query_one("#timer-card", TimerCard).update_state(state)
        if isinstance(self.screen, ZenScreen):
            self.screen.update_state(state)
        self._update_window_title(state)

        # Topbar mute/theme sync
        icons = get_icons()
        self.query_one("#top-theme-btn", Button).label = f"{icons.palette} {pal.label.split()[0]} [t]"

        # Right column: Streaks & Subjects & Countdowns
        streaks = self.store.get_streaks(today=today)
        self.query_one("#streaks-card", StreaksGoalCard).update_data(
            streaks=streaks,
            goal_minutes=self.settings.daily_goal_minutes,
            palette=pal,
        )

        subjects = self.store.list_subjects()
        totals_today = self.store.get_subject_totals(start_date=today, end_date=today)
        totals_all = self.store.get_subject_totals()
        self.query_one("#subjects-card", SubjectsCard).update_data(
            subjects=subjects,
            totals_today=totals_today,
            totals_all=totals_all,
            active_subject_id=self.active_subject_id,
            show_countdown=self.settings.show_countdown,
            palette=pal,
        )

        cd_card = self.query_one("#countdown-card", CountdownCard)
        cd_card.display = self.settings.show_countdown
        if self.settings.show_countdown:
            cd_card.update_data(
                items=self.store.list_countdowns(),
                today=today,
                palette=pal,
            )

        # Heatmap
        weeks = self.settings.heatmap_weeks
        end_monday = today - timedelta(days=today.weekday())
        start_d = end_monday - timedelta(weeks=52)
        summaries = self.store.get_day_summaries(
            start_d,
            today,
            subject_id=self.heatmap_filter_subject_id,
        )
        self.query_one("#heatmap-card", HeatmapCard).update_view(
            today=today,
            selected_date=self.selected_date,
            requested_weeks=weeks,
            goal_minutes=self.settings.daily_goal_minutes,
            filter_subject=self._filter_subject(),
            summaries=summaries,
            palette=pal,
        )

        # Footer shortcut bar
        footer = Text()
        hints = [
            ("Space", "Start/Pause"),
            ("v", "Classic/Reverse"),
            ("1-4", "Presets"),
            ("z", "Zen"),
            ("a", "Log Session"),
            ("r", "Rhythm"),
            ("s", "Settings"),
            ("t", "Theme"),
            ("?", "Help"),
            ("q", "Quit"),
        ]
        for idx, (k, desc) in enumerate(hints):
            if idx > 0:
                footer.append("  ·  ", style=pal.text_muted)
            footer.append(f"[{k}]", style=f"bold {pal.primary}")
            footer.append(f" {desc}", style=pal.text_secondary)
        self.query_one("#app-footer", Static).update(footer)

    # ------------------------------------------------------------------
    # Timer Actions
    # ------------------------------------------------------------------

    def action_toggle_timer(self) -> None:
        if self.status == "running":
            self.accumulated_elapsed = self._elapsed_seconds()
            self.status = "paused"
        elif self.status == "paused":
            self.status = "running"
            self.phase_started_mono = time.monotonic()
            if self.wall_started_at is None:
                self.wall_started_at = datetime.now()
        else:
            self.status = "running"
            self.accumulated_elapsed = 0.0
            self.phase_started_mono = time.monotonic()
            self.wall_started_at = datetime.now()
        self.sync_views()

    def action_stop_and_save(self) -> None:
        if self.status not in ("running", "paused") or self.phase != "study":
            return
        elapsed = self._elapsed_seconds()
        worked_mins = int(elapsed // 60)
        if worked_mins < 1:
            self.notify("Study for at least 1 minute before saving.", severity="warning")
            return

        now = datetime.now()
        started = self.wall_started_at or (now - timedelta(seconds=int(elapsed)))
        self.store.record_session(
            started_at=started,
            ended_at=now,
            duration_minutes=worked_mins,
            break_minutes=0,
            timer_style=self.settings.timer_style,
            subject_id=self.active_subject_id,
        )
        self.status = "idle"
        self.accumulated_elapsed = 0.0
        self.wall_started_at = None

        if self.settings.timer_style == "reverse":
            earned = compute_earned_break(int(elapsed), self.settings.reverse_tiers)
            if earned > 0:
                self.custom_break_minutes = earned
                self.phase = "short_break"
                self.notify(f"Saved {format_human_minutes(worked_mins)}! Earned {earned}m break.")
                if self.settings.auto_start:
                    self.status = "running"
                    self.phase_started_mono = time.monotonic()
                    self.wall_started_at = datetime.now()
            else:
                self.notify(f"Saved {format_human_minutes(worked_mins)} (under 5m threshold — no break earned).")
        else:
            self.notify(f"Saved {format_human_minutes(worked_mins)} study block to heatmap.")

        self.selected_date = date.today()
        self.sync_views()

    def action_reset_timer(self) -> None:
        self.status = "idle"
        self.accumulated_elapsed = 0.0
        self.wall_started_at = None
        self.sync_views()

    def action_toggle_style(self) -> None:
        if self.status == "running":
            self.notify("Pause or reset the timer before switching modes.", severity="warning")
            return
        new_style = "reverse" if self.settings.timer_style == "classic" else "classic"
        self._apply_style(new_style)

    def _apply_style(self, style: str) -> None:
        if self.status == "running":
            self.notify("Pause or reset the timer before switching modes.", severity="warning")
            return
        self.settings.timer_style = style
        self.phase = "study"
        self.status = "idle"
        self.accumulated_elapsed = 0.0
        self.custom_break_minutes = None
        self.store.save_settings(self.settings)
        self.sync_views()

    def _apply_preset(self, work_min: int, short_min: int, long_min: int) -> None:
        if self.status == "running":
            self.notify("Pause or reset the running timer first.", severity="warning")
            return
        self.settings.timer_style = "classic"
        self.settings.work_minutes = work_min
        self.settings.short_break_minutes = short_min
        self.settings.long_break_minutes = long_min
        self.phase = "study"
        self.status = "idle"
        self.accumulated_elapsed = 0.0
        self.custom_break_minutes = None
        self.store.save_settings(self.settings)
        self.sync_views()
        self.notify(f"Preset: {format_human_minutes(work_min)} study / {short_min}m break")

    def action_preset_1(self) -> None:
        self._apply_preset(25, 5, 15)

    def action_preset_2(self) -> None:
        self._apply_preset(50, 10, 20)

    def action_preset_3(self) -> None:
        self._apply_preset(90, 20, 30)

    def action_preset_4(self) -> None:
        self._apply_preset(120, 30, 45)

    def _cycle_subject(self, step: int) -> None:
        ids: list[int | None] = [None] + [s.id for s in self.store.list_subjects()]
        if self.active_subject_id not in ids:
            self.active_subject_id = None
        else:
            idx = ids.index(self.active_subject_id)
            self.active_subject_id = ids[(idx + step) % len(ids)]
        self.sync_views()

    def action_next_subject(self) -> None:
        self._cycle_subject(1)

    def action_prev_subject(self) -> None:
        self._cycle_subject(-1)

    def action_toggle_mute(self) -> None:
        self.settings.muted = not self.settings.muted
        self.store.save_settings(self.settings)
        self.notify("Alerts muted" if self.settings.muted else "Alerts unmuted")
        self.sync_views()

    def action_toggle_countdown(self) -> None:
        self.settings.show_countdown = not self.settings.show_countdown
        self.store.save_settings(self.settings)
        self.sync_views()

    def action_cycle_heatmap_weeks(self) -> None:
        order = [18, 26, 52]
        cur = self.settings.heatmap_weeks
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else 26
        self.settings.heatmap_weeks = nxt
        self.store.save_settings(self.settings)
        self.sync_views()

    def action_cycle_heatmap_filter(self) -> None:
        ids: list[int | None] = [None] + [s.id for s in self.store.list_subjects()]
        if self.heatmap_filter_subject_id not in ids:
            self.heatmap_filter_subject_id = None
        else:
            idx = ids.index(self.heatmap_filter_subject_id)
            self.heatmap_filter_subject_id = ids[(idx + 1) % len(ids)]
        self.sync_views()

    # ------------------------------------------------------------------
    # Modal & Screen Launchers
    # ------------------------------------------------------------------

    def action_open_zen(self) -> None:
        self.push_screen(ZenScreen())

    def action_open_settings(self) -> None:
        def _after(updated: TimerSettings | None) -> None:
            if updated is not None:
                self.settings = updated
                self.store.save_settings(updated)
                if self.status == "idle":
                    self.accumulated_elapsed = 0.0
                self.sync_views()
                self.notify("Settings saved.")

        self.push_screen(SettingsModal(self.settings), _after)

    def action_open_theme(self) -> None:
        def _preview(key: str) -> None:
            self.settings.theme = key
            self.theme = key
            self.sync_views()

        def _after(selected: str | None) -> None:
            if selected:
                self.settings.theme = selected
                self.theme = selected
                self.store.save_settings(self.settings)
            self.sync_views()

        self.push_screen(ThemeModal(self.settings.theme, self._palette(), on_preview=_preview), _after)

    def action_open_manual_log(self, target_date: date | None = None) -> None:
        d = target_date or self.selected_date

        def _after(payload: ManualLogPayload | None) -> None:
            if payload is not None:
                self.store.record_session(
                    started_at=payload.started_at,
                    ended_at=payload.ended_at,
                    duration_minutes=payload.duration_minutes,
                    break_minutes=payload.break_minutes,
                    timer_style="manual",
                    subject_id=payload.subject_id,
                    note=payload.note,
                )
                self.selected_date = payload.started_at.date()
                self.sync_views()
                self.notify(f"Logged {format_human_minutes(payload.duration_minutes)} on {self.selected_date.isoformat()}.")

        self.push_screen(
            ManualLogModal(d, self.store.list_subjects(), self.active_subject_id),
            _after,
        )

    def action_open_rhythm(self) -> None:
        def _delete_session(session_id: int):
            self.store.delete_session(session_id)
            self.sync_views()
            return self.store.get_study_rhythm()

        def _after(action: str | None) -> None:
            if action == "add_session":
                self.action_open_manual_log(self.selected_date)

        self.push_screen(
            RhythmScreen(
                self.store.get_study_rhythm(),
                self._palette(),
                on_delete_session=_delete_session,
                on_request_add=self.action_open_manual_log,
            ),
            _after,
        )

    def action_open_subjects(self) -> None:
        def _add_sub(name: str, color: str) -> Subject:
            created = self.store.add_subject(name, color)
            self.active_subject_id = created.id
            self.sync_views()
            return created

        def _del_sub(sid: int) -> None:
            self.store.delete_subject(sid)
            if self.active_subject_id == sid:
                self.active_subject_id = None
            if self.heatmap_filter_subject_id == sid:
                self.heatmap_filter_subject_id = None
            self.sync_views()

        self.push_screen(
            SubjectModal(
                self.store.list_subjects(),
                self._palette(),
                on_add=_add_sub,
                on_delete=_del_sub,
            ),
            lambda _: self.sync_views(),
        )

    def action_open_countdowns(self) -> None:
        def _add_cd(title: str, target: date):
            created = self.store.add_countdown(title, target)
            self.sync_views()
            return created

        def _del_cd(cid: int) -> None:
            self.store.delete_countdown(cid)
            self.sync_views()

        self.push_screen(
            CountdownModal(self.store.list_countdowns(), on_add=_add_cd, on_delete=_del_cd),
            lambda _: self.sync_views(),
        )

    def action_open_help(self) -> None:
        self.push_screen(HelpModal())

    def _prepare_db_for_git(self) -> None:
        """Flush SQLite transactions and checkpoints to disk before Git inspection."""
        if self.store.conn.in_transaction:
            self.store.conn.commit()
        self.store.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    async def _run_git_sync(self) -> GitSyncResult:
        self._prepare_db_for_git()
        return await asyncio.to_thread(sync_db_to_remote, self.store.db_path)

    async def action_quit(self) -> None:
        if isinstance(self.screen, SyncExitModal):
            return
        if not self.demo_mode and str(self.store.db_path) != ":memory:":
            self._prepare_db_for_git()
            status = await asyncio.to_thread(inspect_db_sync_status, self.store.db_path)
            if status.needs_sync:
                def _after_sync(choice: str | None) -> None:
                    if choice in ("synced", "skip"):
                        self.exit()

                self.push_screen(
                    SyncExitModal(status, on_sync=self._run_git_sync),
                    _after_sync,
                )
                return
        self.exit()

    # ------------------------------------------------------------------
    # Message Handlers from Child Bento Cards
    # ------------------------------------------------------------------

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "top-theme-btn":
            self.action_open_theme()
        elif bid == "top-rhythm-btn":
            self.action_open_rhythm()
        elif bid == "top-settings-btn":
            self.action_open_settings()
        elif bid == "top-help-btn":
            self.action_open_help()

    def on_timer_card_toggle_start_pause(self, _: TimerCard.ToggleStartPause) -> None:
        self.action_toggle_timer()

    def on_timer_card_stop_and_save(self, _: TimerCard.StopAndSave) -> None:
        self.action_stop_and_save()

    def on_timer_card_reset_timer(self, _: TimerCard.ResetTimer) -> None:
        self.action_reset_timer()

    def on_timer_card_switch_style(self, event: TimerCard.SwitchStyle) -> None:
        self._apply_style(event.style)

    def on_timer_card_switch_phase(self, event: TimerCard.SwitchPhase) -> None:
        if self.status == "running":
            self.notify("Pause or reset before switching phases.", severity="warning")
            return
        self.phase = event.phase
        self.status = "idle"
        self.accumulated_elapsed = 0.0
        self.custom_break_minutes = None
        self.sync_views()

    def on_timer_card_apply_preset(self, event: TimerCard.ApplyPreset) -> None:
        self._apply_preset(event.work_min, event.short_min, event.long_min)

    def on_timer_card_cycle_subject(self, _: TimerCard.CycleSubject) -> None:
        self.action_next_subject()

    def on_timer_card_toggle_auto_start(self, _: TimerCard.ToggleAutoStart) -> None:
        self.settings.auto_start = not self.settings.auto_start
        self.store.save_settings(self.settings)
        self.sync_views()

    def on_timer_card_toggle_mute(self, _: TimerCard.ToggleMute) -> None:
        self.action_toggle_mute()

    def on_timer_card_open_settings(self, _: TimerCard.OpenSettings) -> None:
        self.action_open_settings()

    def on_timer_card_open_zen(self, _: TimerCard.OpenZen) -> None:
        self.action_open_zen()

    def on_streaks_goal_card_edit_goal_requested(self, _: StreaksGoalCard.EditGoalRequested) -> None:
        self.action_open_settings()

    def on_subjects_card_subject_selected(self, event: SubjectsCard.SubjectSelected) -> None:
        self.active_subject_id = event.subject_id
        self.sync_views()

    def on_subjects_card_add_subject_requested(self, _: SubjectsCard.AddSubjectRequested) -> None:
        self.action_open_subjects()

    def on_subjects_card_toggle_countdown_requested(self, _: SubjectsCard.ToggleCountdownRequested) -> None:
        self.action_toggle_countdown()

    def on_countdown_card_manage_countdowns_requested(self, _: CountdownCard.ManageCountdownsRequested) -> None:
        self.action_open_countdowns()

    def on_heatmap_card_timeframe_changed(self, event: HeatmapCard.TimeframeChanged) -> None:
        self.settings.heatmap_weeks = event.weeks
        self.store.save_settings(self.settings)
        self.sync_views()

    def on_heatmap_card_cycle_filter_requested(self, _: HeatmapCard.CycleFilterRequested) -> None:
        self.action_cycle_heatmap_filter()

    def on_heatmap_card_log_session_requested(self, event: HeatmapCard.LogSessionRequested) -> None:
        self.action_open_manual_log(event.target_date)

    def on_heatmap_card_open_rhythm_requested(self, _: HeatmapCard.OpenRhythmRequested) -> None:
        self.action_open_rhythm()

    def on_heatmap_grid_day_selected(self, event) -> None:
        self.selected_date = event.day

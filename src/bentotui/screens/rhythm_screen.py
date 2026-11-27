"""Study Rhythm modal: deep analytics, charts, subject breakdown, and session history."""

from __future__ import annotations

from datetime import date

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Static

from bentotui.duration import format_human_minutes
from bentotui.icons import get_icons
from bentotui.models import SessionRecord, StudyRhythm
from bentotui.themes import ThemePalette
from bentotui.widgets.timer_digits import render_fractional_bar

_SPARK_BARS = " ▁▂▃▄▅▆▇█"


class RhythmScreen(ModalScreen[str | None]):
    """Bentodoro 'Your study rhythm' analytics and session history screen."""

    BINDINGS = [
        ("escape,r", "close_modal", "Close"),
        ("a", "request_add", "Log Session"),
    ]

    def __init__(
        self,
        rhythm: StudyRhythm,
        palette: ThemePalette,
        *,
        on_delete_session,
        on_request_add,
    ) -> None:
        super().__init__()
        self.rhythm = rhythm
        self.palette = palette
        self.on_delete_session = on_delete_session
        self.on_request_add = on_request_add
        self.subject_scope = "all"  # "today" | "week" | "all"
        self._session_btn_map: dict[str, int] = {}
        self._render_gen: int = 0

    def compose(self) -> ComposeResult:
        icons = get_icons()
        with Vertical(id="rhythm-dialog", classes="modal-dialog modal-wide"):
            with Horizontal(classes="modal-header"):
                yield Static(f"{icons.chart} YOUR STUDY RHYTHM", classes="modal-title")
                yield Static("", classes="flex-spacer")
                yield Button(f"{icons.plus} Log Session [a]", id="ry-add-btn", classes="pill-btn")
                yield Button("Close [Esc]", id="ry-close-btn", classes="ghost-cta")
            yield Static("See where your focus goes and manage session history", classes="modal-subtitle")

            with VerticalScroll(id="rhythm-scroll"):
                yield Static("", id="ry-summary-strip")
                with Horizontal(id="ry-charts-row"):
                    with Vertical(classes="sub-panel"):
                        yield Static("LAST 7 DAYS", classes="section-label")
                        yield Static("", id="ry-7day-chart")
                    with Vertical(classes="sub-panel"):
                        yield Static("WEEKDAY RHYTHM (AVG/DAY)", classes="section-label")
                        yield Static("", id="ry-weekday-chart")

                with Horizontal(id="ry-bottom-row"):
                    with Vertical(classes="sub-panel"):
                        yield Static("24H TIME-OF-DAY FOCUS", classes="section-label")
                        yield Static("", id="ry-hourly-chart")
                        yield Static("", id="ry-style-split")
                    with Vertical(classes="sub-panel"):
                        with Horizontal(classes="section-header-row"):
                            yield Static("SUBJECT TOTALS", classes="section-label")
                            yield Static("", classes="flex-spacer")
                            yield Button("Today", id="ry-sub-today", classes="seg-btn")
                            yield Button("Week", id="ry-sub-week", classes="seg-btn")
                            yield Button("All", id="ry-sub-all", classes="seg-btn")
                        yield Static("", id="ry-subjects-chart")

                with Vertical(classes="sub-panel"):
                    yield Static("RECENT SESSION HISTORY (click Del to remove an entry)", classes="section-label")
                    yield Vertical(id="ry-history-list")

    def on_mount(self) -> None:
        self.refresh_rhythm(self.rhythm)

    def refresh_rhythm(self, rhythm: StudyRhythm) -> None:
        self.rhythm = rhythm
        pal = self.palette
        icons = get_icons()
        st = rhythm.streaks

        # Summary strip (clean two-row layout so metrics never wrap mid-label)
        summary = Text()
        row1 = [
            ("All-Time Focus", format_human_minutes(st.all_time_minutes), pal.primary),
            ("Completed", f"{st.all_time_sessions} sessions", pal.foreground),
            ("Active Days", f"{st.active_days} days", pal.secondary),
        ]
        for idx, (lbl, val, col) in enumerate(row1):
            if idx > 0:
                summary.append("   |   ", style=pal.text_muted)
            summary.append(f"{lbl}: ", style=pal.text_secondary)
            summary.append(val, style=f"bold {col}")
        summary.append("\n")
        row2 = [
            ("Current Streak", f"{st.current_streak} days", pal.primary if st.current_streak else pal.text_muted),
            ("Best Streak", f"{st.best_streak} days", pal.success),
            ("Today", format_human_minutes(st.today_minutes), pal.foreground),
        ]
        for idx, (lbl, val, col) in enumerate(row2):
            if idx > 0:
                summary.append("   |   ", style=pal.text_muted)
            summary.append(f"{lbl}: ", style=pal.text_secondary)
            summary.append(val, style=f"bold {col}")
        self.query_one("#ry-summary-strip", Static).update(summary)

        # Last 7 days bars
        max_7d = max([m for _, m in rhythm.last_7_days] + [60])
        chart_7d = Text()
        for idx, (d, mins) in enumerate(rhythm.last_7_days):
            if idx > 0:
                chart_7d.append("\n")
            day_tag = d.strftime("%a %d")
            chart_7d.append(f"{day_tag:<7} ", style=pal.foreground if d == date.today() else pal.text_secondary)
            chart_7d.append_text(
                render_fractional_bar(mins / max_7d, 20, fill_color=pal.primary, track_color=pal.heatmap_levels[0])
            )
            chart_7d.append(f"  {format_human_minutes(mins)}", style=pal.foreground if mins else pal.text_muted)
        self.query_one("#ry-7day-chart", Static).update(chart_7d)

        # Weekday rhythm bars
        max_wd = max([m for _, m in rhythm.weekday_averages] + [30])
        chart_wd = Text()
        for idx, (wd_name, mins) in enumerate(rhythm.weekday_averages):
            if idx > 0:
                chart_wd.append("\n")
            chart_wd.append(f"{wd_name:<4} ", style=pal.text_secondary)
            chart_wd.append_text(
                render_fractional_bar(mins / max_wd, 20, fill_color=pal.secondary, track_color=pal.heatmap_levels[0])
            )
            chart_wd.append(f"  {format_human_minutes(mins)}", style=pal.foreground if mins else pal.text_muted)
        self.query_one("#ry-weekday-chart", Static).update(chart_wd)

        # 24h distribution spark chart
        max_hr = max(rhythm.hourly_totals + [1])
        hourly_txt = Text()
        for hr, mins in enumerate(rhythm.hourly_totals):
            if mins == 0:
                hourly_txt.append("▁", style=pal.heatmap_levels[0])
            else:
                level_idx = max(1, min(8, round((mins / max_hr) * 8)))
                col = pal.primary if mins >= max_hr * 0.65 else pal.secondary
                hourly_txt.append(_SPARK_BARS[level_idx], style=col)
            if hr < 23:
                hourly_txt.append(" ")
        hourly_txt.append("\n")
        hourly_txt.append("00          06          12          18       23", style=pal.text_muted)
        peak_hr = max(range(24), key=lambda h: rhythm.hourly_totals[h])
        if rhythm.hourly_totals[peak_hr] > 0:
            hourly_txt.append(
                f"\nPeak Hour: {peak_hr:02d}:00 ({format_human_minutes(rhythm.hourly_totals[peak_hr])})",
                style=pal.text_secondary,
            )
        else:
            hourly_txt.append("\nNo hourly sessions logged yet.", style=pal.text_muted)
        self.query_one("#ry-hourly-chart", Static).update(hourly_txt)

        # Style split
        total_style_mins = max(1, rhythm.classic_minutes + rhythm.reverse_minutes + rhythm.manual_minutes)
        split_txt = Text()
        split_txt.append("Mode: ", style=pal.text_muted)
        split_txt.append(
            f"Classic {format_human_minutes(rhythm.classic_minutes)} ({round(rhythm.classic_minutes * 100 / total_style_mins)}%)",
            style=pal.primary,
        )
        split_txt.append(" · ", style=pal.text_muted)
        split_txt.append(
            f"Reverse {format_human_minutes(rhythm.reverse_minutes)}",
            style=pal.success,
        )
        if rhythm.manual_minutes > 0:
            split_txt.append(f" · Manual {format_human_minutes(rhythm.manual_minutes)}", style=pal.text_secondary)
        self.query_one("#ry-style-split", Static).update(split_txt)

        self._render_subjects_chart()
        self._render_history(rhythm.recent_sessions, icons)

    def _render_subjects_chart(self) -> None:
        pal = self.palette
        for scope in ("today", "week", "all"):
            self.query_one(f"#ry-sub-{scope}", Button).set_class(self.subject_scope == scope, "-active")

        if self.subject_scope == "today":
            items = self.rhythm.subject_totals_today
        elif self.subject_scope == "week":
            items = self.rhythm.subject_totals_week
        else:
            items = self.rhythm.subject_totals_all

        txt = Text()
        if not items:
            txt.append("No sessions recorded in this timeframe.", style=pal.text_muted)
        else:
            max_m = max([i.minutes for i in items] + [1])
            for idx, item in enumerate(items[:6]):
                if idx > 0:
                    txt.append("\n")
                name = item.name if len(item.name) <= 15 else item.name[:14] + "…"
                txt.append(f"● {name:<15} ", style=item.color)
                txt.append_text(
                    render_fractional_bar(item.minutes / max_m, 12, fill_color=item.color, track_color=pal.heatmap_levels[0])
                )
                txt.append(f" {format_human_minutes(item.minutes):>7}", style=pal.foreground)
        self.query_one("#ry-subjects-chart", Static).update(txt)

    def _render_history(self, sessions: list[SessionRecord], icons) -> None:
        pal = self.palette
        self._render_gen += 1
        gen = self._render_gen
        container = self.query_one("#ry-history-list", Vertical)
        container.remove_children()
        self._session_btn_map.clear()

        if not sessions:
            container.mount(Static("No sessions logged yet. Press [a] to log a past session.", classes="hint-label"))
            return

        for rec in sessions[:25]:
            bid = f"del-sess-{gen}-{rec.id}"
            self._session_btn_map[bid] = rec.id
            summary = Text()
            summary.append(rec.started_at.strftime("%b %d %H:%M"), style=pal.text_secondary)
            summary.append("  ")
            summary.append(f"{format_human_minutes(rec.duration_minutes):<7}", style=f"bold {pal.primary}")
            summary.append(f" {icons.dot} {rec.subject_name:<18}", style=rec.subject_color)
            summary.append(f" [{rec.timer_style}]", style=pal.text_muted)
            if rec.note:
                summary.append(f"  {rec.note[:28]}", style=pal.text_secondary)
            row = Horizontal(
                Static(summary, classes="history-item-text"),
                Button("Del", id=bid, classes="danger-mini-btn"),
                classes="history-row",
            )
            container.mount(row)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "ry-close-btn":
            self.dismiss(None)
        elif bid == "ry-add-btn":
            self.action_request_add()
        elif bid in ("ry-sub-today", "ry-sub-week", "ry-sub-all"):
            self.subject_scope = bid.replace("ry-sub-", "")
            self._render_subjects_chart()
        elif bid in self._session_btn_map:
            sid = self._session_btn_map[bid]
            updated = self.on_delete_session(sid)
            self.refresh_rhythm(updated)

    def action_request_add(self) -> None:
        self.dismiss("add_session")

    def action_close_modal(self) -> None:
        self.dismiss(None)

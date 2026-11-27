"""Interactive GitHub-style Activity Heatmap bento card and day inspector."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Button, Static

from bentotui.duration import format_human_minutes
from bentotui.icons import get_icons
from bentotui.models import DaySummary, Subject
from bentotui.themes import ThemePalette, get_palette


@dataclass(frozen=True, slots=True)
class GridGeometry:
    """Shared layout coordinates for both rendering and mouse hit-testing."""

    first_monday: date
    visible_weeks: int
    left_pad: int
    label_width: int = 4
    top_rows: int = 1  # Month label row


def compute_intensity_level(minutes: int, goal_minutes: int) -> int:
    """Map study minutes to 5 heatmap levels (0..4) scaled to the user's daily goal."""
    if minutes <= 0:
        return 0
    target = max(30, goal_minutes)
    ratio = minutes / target
    if ratio < 0.25:
        return 1
    if ratio < 0.55:
        return 2
    if ratio < 1.0:
        return 3
    return 4


class HeatmapGrid(Widget):
    """Focusable 7xN calendar grid with keyboard cursor and mouse click support."""

    can_focus = True

    class DaySelected(Message):
        """Posted when the user selects a day cell via click or keyboard."""

        def __init__(self, day: date) -> None:
            self.day = day
            super().__init__()

    BINDINGS = [
        ("left,h", "move_day(-7)", "Previous week"),
        ("right,l", "move_day(7)", "Next week"),
        ("up,k", "move_day(-1)", "Previous day"),
        ("down,j", "move_day(1)", "Next day"),
        ("t", "jump_today", "Jump to today"),
    ]

    def __init__(self, *, id: str | None = None) -> None:
        super().__init__(id=id)
        self.today: date = date.today()
        self.selected_date: date = self.today
        self.requested_weeks: int = 26
        self.goal_minutes: int = 240
        self.summaries: dict[date, DaySummary] = {}
        self.palette: ThemePalette = get_palette("obsidian")

    def update_data(
        self,
        *,
        today: date,
        selected_date: date,
        requested_weeks: int,
        goal_minutes: int,
        summaries: dict[date, DaySummary],
        palette: ThemePalette,
    ) -> None:
        self.today = today
        self.selected_date = min(selected_date, today)
        self.requested_weeks = requested_weeks
        self.goal_minutes = goal_minutes
        self.summaries = summaries
        self.palette = palette
        self.refresh()

    def _geometry(self) -> GridGeometry:
        avail_w = max(24, self.size.width or 80)
        label_w = 4
        max_fit_weeks = max(8, (avail_w - label_w) // 2)
        visible_weeks = min(self.requested_weeks, max_fit_weeks)
        end_monday = self.today - timedelta(days=self.today.weekday())
        first_monday = end_monday - timedelta(weeks=visible_weeks - 1)
        grid_w = label_w + visible_weeks * 2
        left_pad = max(0, (avail_w - grid_w) // 2)
        return GridGeometry(
            first_monday=first_monday,
            visible_weeks=visible_weeks,
            left_pad=left_pad,
            label_width=label_w,
        )

    def render(self) -> Text:
        icons = get_icons()
        geom = self._geometry()
        pal = self.palette
        out = Text()

        # Row 0: Month header strip
        month_row = [" "] * (geom.left_pad + geom.label_width + geom.visible_weeks * 2)
        next_allowed_pos = geom.left_pad + geom.label_width
        prev_month: int | None = None
        for w in range(geom.visible_weeks):
            col_monday = geom.first_monday + timedelta(weeks=w)
            # Use Wednesday of the week when deciding month label for cleaner visual boundary
            rep_day = col_monday + timedelta(days=2)
            if rep_day > self.today:
                rep_day = col_monday
            if prev_month is None or rep_day.month != prev_month:
                pos = geom.left_pad + geom.label_width + w * 2
                if pos >= next_allowed_pos and pos + 3 <= len(month_row):
                    label = rep_day.strftime("%b")
                    for i, ch in enumerate(label):
                        month_row[pos + i] = ch
                    next_allowed_pos = pos + 6
                prev_month = rep_day.month
        out.append("".join(month_row).rstrip(), style=pal.text_muted)

        day_labels = ["Mon ", "    ", "Wed ", "    ", "Fri ", "    ", "    "]
        for row_idx in range(7):
            out.append("\n")
            if geom.left_pad:
                out.append(" " * geom.left_pad)
            out.append(day_labels[row_idx], style=pal.text_muted)
            for w in range(geom.visible_weeks):
                cell_date = geom.first_monday + timedelta(weeks=w, days=row_idx)
                if cell_date > self.today:
                    out.append("  ")
                    continue

                summary = self.summaries.get(cell_date)
                mins = summary.study_minutes if summary else 0
                level = compute_intensity_level(mins, self.goal_minutes)
                color = pal.heatmap_levels[level]

                if cell_date == self.selected_date:
                    # Bright framed marker so cursor cell pops on both empty and Level-4 days
                    out.append(icons.block_cursor, style=f"bold {pal.foreground} on {color}")
                    out.append(" ")
                else:
                    out.append(icons.block_filled, style=color)
                    out.append(" ")

        return out

    def on_click(self, event: events.Click) -> None:
        self.focus()
        geom = self._geometry()
        rel_y = event.y - geom.top_rows
        rel_x = event.x - geom.left_pad - geom.label_width
        if not (0 <= rel_y < 7) or not (0 <= rel_x < geom.visible_weeks * 2):
            return
        week_idx = rel_x // 2
        clicked = geom.first_monday + timedelta(weeks=week_idx, days=rel_y)
        if clicked <= self.today:
            self.selected_date = clicked
            self.refresh()
            self.post_message(self.DaySelected(clicked))

    def action_move_day(self, delta: int) -> None:
        geom = self._geometry()
        candidate = self.selected_date + timedelta(days=delta)
        if candidate > self.today:
            candidate = self.today
        if candidate < geom.first_monday:
            candidate = geom.first_monday
        if candidate != self.selected_date:
            self.selected_date = candidate
            self.refresh()
            self.post_message(self.DaySelected(candidate))

    def action_jump_today(self) -> None:
        self.selected_date = self.today
        self.refresh()
        self.post_message(self.DaySelected(self.today))


class HeatmapCard(Vertical):
    """Complete Activity Heatmap card with timeframe/filter controls and Day Inspector."""

    class TimeframeChanged(Message):
        def __init__(self, weeks: int) -> None:
            self.weeks = weeks
            super().__init__()

    class CycleFilterRequested(Message):
        pass

    class LogSessionRequested(Message):
        def __init__(self, target_date: date) -> None:
            self.target_date = target_date
            super().__init__()

    class OpenRhythmRequested(Message):
        pass

    def __init__(self, *, id: str | None = None) -> None:
        super().__init__(id=id, classes="bento-card")
        self.selected_date: date = date.today()
        self.today: date = date.today()
        self.requested_weeks: int = 26
        self.goal_minutes: int = 240
        self.filter_subject: Subject | None = None
        self.summaries: dict[date, DaySummary] = {}
        self.palette: ThemePalette = get_palette("obsidian")

    def compose(self) -> ComposeResult:
        icons = get_icons()
        with Horizontal(classes="card-header-row"):
            yield Static(f"{icons.calendar} ACTIVITY HEATMAP", id="hm-title", classes="card-title")
            yield Button("All Subjects", id="hm-filter-btn", classes="pill-btn")
            yield Static("", id="hm-spacer", classes="flex-spacer")
            with Horizontal(id="hm-weeks-group"):
                yield Button("18w", id="hm-18w", classes="seg-btn")
                yield Button("26w", id="hm-26w", classes="seg-btn")
                yield Button("52w", id="hm-52w", classes="seg-btn")
            yield Static("", id="hm-legend")
        yield HeatmapGrid(id="hm-grid")
        with Horizontal(id="hm-inspector-row"):
            yield Static("", id="hm-inspector-text")
            with Horizontal(id="hm-inspector-actions"):
                yield Button(f"{icons.plus} Log [a]", id="hm-log-btn", classes="pill-btn")
                yield Button(f"{icons.chart} Rhythm [r]", id="hm-rhythm-btn", classes="pill-btn")

    def update_view(
        self,
        *,
        today: date,
        selected_date: date,
        requested_weeks: int,
        goal_minutes: int,
        filter_subject: Subject | None,
        summaries: dict[date, DaySummary],
        palette: ThemePalette,
    ) -> None:
        self.today = today
        self.selected_date = min(selected_date, today)
        self.requested_weeks = requested_weeks
        self.goal_minutes = goal_minutes
        self.filter_subject = filter_subject
        self.summaries = summaries
        self.palette = palette

        icons = get_icons()
        filter_btn = self.query_one("#hm-filter-btn", Button)
        filter_btn.label = (
            f"{icons.tag} {filter_subject.name}" if filter_subject else f"{icons.tag} All Subjects"
        )

        for weeks in (18, 26, 52):
            btn = self.query_one(f"#hm-{weeks}w", Button)
            if weeks == requested_weeks:
                btn.add_class("-active")
            else:
                btn.remove_class("-active")

        legend = Text()
        legend.append("Less ", style=palette.text_muted)
        for idx, color in enumerate(palette.heatmap_levels):
            legend.append(icons.block_filled, style=color)
            if idx < len(palette.heatmap_levels) - 1:
                legend.append(" ")
        legend.append(" More", style=palette.text_muted)
        self.query_one("#hm-legend", Static).update(legend)

        grid = self.query_one("#hm-grid", HeatmapGrid)
        grid.update_data(
            today=today,
            selected_date=self.selected_date,
            requested_weeks=requested_weeks,
            goal_minutes=goal_minutes,
            summaries=summaries,
            palette=palette,
        )
        self._refresh_inspector()

    def _refresh_inspector(self) -> None:
        icons = get_icons()
        pal = self.palette
        d = self.selected_date
        summary = self.summaries.get(d)
        text = Text()
        if d == self.today:
            text.append(" TODAY ", style=f"bold {pal.background} on {pal.primary}")
            text.append(" ")
        text.append(d.strftime("%a, %b %d, %Y"), style=f"bold {pal.foreground}")

        if not summary or summary.study_minutes == 0:
            text.append("  ·  ", style=pal.text_muted)
            text.append("No study logged", style=pal.text_muted)
            text.append("  (press [a] to add a session)", style=pal.text_secondary)
        else:
            pct = round((summary.study_minutes / max(1, self.goal_minutes)) * 100)
            text.append("  ·  ", style=pal.text_muted)
            text.append(format_human_minutes(summary.study_minutes), style=f"bold {pal.primary}")
            text.append(" ")
            text.append("studied", style=pal.text_secondary)
            text.append(f" ({pct}% goal)", style=pal.success if pct >= 100 else pal.text_muted)
            text.append("  ·  ", style=pal.text_muted)
            sess_word = "session" if summary.sessions == 1 else "sessions"
            text.append(f"{summary.sessions} {sess_word}", style=pal.foreground)
            if summary.break_minutes > 0:
                text.append("  ·  ", style=pal.text_muted)
                text.append(f"{format_human_minutes(summary.break_minutes)} break", style=pal.success)
            if summary.subjects:
                top_subs = sorted(summary.subjects.items(), key=lambda kv: -kv[1])[:2]
                text.append("  ·  ", style=pal.text_muted)
                for idx, (sub_name, sub_mins) in enumerate(top_subs):
                    if idx > 0:
                        text.append(", ", style=pal.text_muted)
                    text.append(f"{icons.dot} {sub_name}", style=pal.text_secondary)
                    text.append(" ")
                    text.append(format_human_minutes(sub_mins), style=pal.foreground)

        self.query_one("#hm-inspector-text", Static).update(text)

    def on_heatmap_grid_day_selected(self, event: HeatmapGrid.DaySelected) -> None:
        self.selected_date = event.day
        self._refresh_inspector()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "hm-18w":
            self.post_message(self.TimeframeChanged(18))
        elif bid == "hm-26w":
            self.post_message(self.TimeframeChanged(26))
        elif bid == "hm-52w":
            self.post_message(self.TimeframeChanged(52))
        elif bid == "hm-filter-btn":
            self.post_message(self.CycleFilterRequested())
        elif bid == "hm-log-btn":
            self.post_message(self.LogSessionRequested(self.selected_date))
        elif bid == "hm-rhythm-btn":
            self.post_message(self.OpenRhythmRequested())

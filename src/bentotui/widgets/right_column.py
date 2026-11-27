"""Top-right bento column: Streaks & Daily Goal, Subject Tracker, and Countdown."""

from __future__ import annotations

from datetime import date

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.widgets import Button, Static

from bentotui.duration import format_human_minutes
from bentotui.icons import get_icons
from bentotui.models import CountdownItem, StreakSummary, Subject, SubjectTotal
from bentotui.themes import ThemePalette, get_palette
from bentotui.widgets.timer_digits import render_fractional_bar


class StreaksGoalCard(Vertical):
    """Displays current/best streak and progress toward today's study-hours goal."""

    class EditGoalRequested(Message):
        pass

    def __init__(self, *, id: str | None = None) -> None:
        super().__init__(id=id, classes="bento-card")

    def compose(self) -> ComposeResult:
        icons = get_icons()
        with Horizontal(classes="card-header-row"):
            yield Static(f"{icons.flame} STREAKS & GOAL", classes="card-title")
            yield Static("", classes="flex-spacer")
            yield Button("Edit Goal [s]", id="streak-edit-goal-btn", classes="pill-btn")
        yield Static("", id="streak-hero-row")
        yield Static("", id="streak-goal-label")
        yield Static("", id="streak-goal-bar")
        yield Static("", id="streak-meta-row")

    def update_data(
        self,
        *,
        streaks: StreakSummary,
        goal_minutes: int,
        palette: ThemePalette,
    ) -> None:
        icons = get_icons()
        pal = palette
        compact = (self.size.width or 48) < 46

        hero = Text()
        streak_color = pal.primary if streaks.current_streak > 0 else pal.text_muted
        hero.append(f"{icons.flame} ", style=f"bold {streak_color}")
        hero.append(f"{streaks.current_streak}d", style=f"bold {streak_color}")
        if not compact:
            hero.append(" ")
            hero.append("streak", style=pal.text_secondary)
        hero.append(" · " if compact else "  ·  ", style=pal.text_muted)
        hero.append(f"Best {streaks.best_streak}d", style=pal.foreground)
        hero.append(" · " if compact else "  ·  ", style=pal.text_muted)
        hero.append(f"{streaks.today_sessions} sess", style=pal.text_secondary)
        self.query_one("#streak-hero-row", Static).update(hero)

        target = max(1, goal_minutes)
        ratio = streaks.today_minutes / target
        pct = round(ratio * 100)
        achieved = streaks.today_minutes >= target

        goal_lbl = Text()
        goal_lbl.append("Goal " if compact else "Today's Goal  ", style=pal.text_secondary)
        goal_lbl.append(format_human_minutes(streaks.today_minutes), style=f"bold {pal.foreground}")
        goal_lbl.append(" ")
        goal_lbl.append("/", style=pal.text_muted)
        goal_lbl.append(" ")
        goal_lbl.append(format_human_minutes(target), style=pal.text_muted)
        if achieved:
            goal_lbl.append(f"  {icons.check} Goal!", style=f"bold {pal.success}")
        else:
            goal_lbl.append(f"  ({pct}%)", style=pal.primary)
        self.query_one("#streak-goal-label", Static).update(goal_lbl)

        bar_w = max(16, min(38, (self.size.width or 42) - 6))
        fill_col = pal.success if achieved else pal.primary
        self.query_one("#streak-goal-bar", Static).update(
            render_fractional_bar(ratio, bar_w, fill_color=fill_col, track_color=pal.heatmap_levels[0])
        )

        meta = Text()
        meta.append("Week: ", style=pal.text_muted)
        meta.append(format_human_minutes(streaks.week_minutes), style=pal.foreground)
        meta.append(" · All: " if compact else "  ·  All-Time: ", style=pal.text_muted)
        meta.append(format_human_minutes(streaks.all_time_minutes), style=pal.foreground)
        meta.append(" ")
        meta.append(f"({streaks.active_days}d)", style=pal.text_muted)
        self.query_one("#streak-meta-row", Static).update(meta)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "streak-edit-goal-btn":
            self.post_message(self.EditGoalRequested())


def fill_color_safe(color: str) -> str:
    return color


class SubjectsCard(Vertical):
    """Subject / Course tracker with click-to-tag and today's breakdown."""

    class SubjectSelected(Message):
        def __init__(self, subject_id: int | None) -> None:
            self.subject_id = subject_id
            super().__init__()

    class AddSubjectRequested(Message):
        pass

    class ToggleCountdownRequested(Message):
        pass

    def __init__(self, *, id: str | None = None) -> None:
        super().__init__(id=id, classes="bento-card")
        self._row_map: dict[str, int | None] = {}
        self._render_gen: int = 0
        self._last_signature: tuple | None = None

    def compose(self) -> ComposeResult:
        icons = get_icons()
        with Horizontal(classes="card-header-row"):
            yield Static(f"{icons.book} SUBJECTS", classes="card-title")
            yield Static("", classes="flex-spacer")
            yield Button(f"{icons.plus} Add [n]", id="sub-add-btn", classes="pill-btn")
            yield Button("Deadlines [c]", id="sub-countdown-btn", classes="pill-btn")
        yield VerticalScroll(id="subjects-list")

    def update_data(
        self,
        *,
        subjects: list[Subject],
        totals_today: list[SubjectTotal],
        totals_all: list[SubjectTotal],
        active_subject_id: int | None,
        show_countdown: bool,
        palette: ThemePalette,
    ) -> None:
        icons = get_icons()
        self.query_one("#sub-countdown-btn", Button).set_class(show_countdown, "-active")

        today_by_id = {t.subject_id: t.minutes for t in totals_today}
        all_by_id = {t.subject_id: t.minutes for t in totals_all}

        compact = (self.size.width or 48) < 44
        sig = (
            tuple((s.id, s.name, s.color) for s in subjects),
            tuple(sorted((k or -1, v) for k, v in today_by_id.items())),
            tuple(sorted((k or -1, v) for k, v in all_by_id.items())),
            active_subject_id,
            palette.key,
            compact,
        )
        if sig == self._last_signature:
            return
        self._last_signature = sig

        self._render_gen += 1
        gen = self._render_gen

        container = self.query_one("#subjects-list", VerticalScroll)
        container.remove_children()
        self._row_map.clear()

        name_w = 15 if compact else 19
        # General (untagged) option
        gen_id = f"sub-row-{gen}-none"
        self._row_map[gen_id] = None
        gen_today = format_human_minutes(today_by_id.get(None, 0))
        gen_all = format_human_minutes(all_by_id.get(None, 0))
        gen_is_act = active_subject_id is None
        gen_lbl = Text()
        gen_lbl.append(f"{icons.dot} ", style=palette.text_secondary)
        gen_lbl.append(f"{'General (All)':<{name_w}} ", style=f"bold {palette.foreground}" if gen_is_act else palette.foreground)
        if compact:
            gen_lbl.append(f"{gen_today:>5} · {gen_all:<6}", style=palette.text_muted)
        else:
            gen_lbl.append(f"{gen_today:>6} today · {gen_all:<7}", style=palette.text_muted)
        if gen_is_act:
            gen_lbl.append(f" {icons.check}", style=f"bold {palette.primary}")
        gen_btn = Button(
            gen_lbl,
            id=gen_id,
            classes="subject-row-btn" + (" -active" if gen_is_act else ""),
        )
        container.mount(gen_btn)

        for sub in subjects:
            bid = f"sub-row-{gen}-{sub.id}"
            self._row_map[bid] = sub.id
            t_mins = format_human_minutes(today_by_id.get(sub.id, 0))
            a_mins = format_human_minutes(all_by_id.get(sub.id, 0))
            is_act = active_subject_id == sub.id
            short_name = sub.name if len(sub.name) <= name_w else sub.name[: name_w - 1] + "…"
            label = Text()
            label.append(f"{icons.dot} ", style=f"bold {sub.color}")
            label.append(f"{short_name:<{name_w}} ", style=f"bold {palette.foreground}" if is_act else palette.foreground)
            if compact:
                label.append(f"{t_mins:>5} · {a_mins:<6}", style=palette.text_muted)
            else:
                label.append(f"{t_mins:>6} today · {a_mins:<7}", style=palette.text_muted)
            if is_act:
                label.append(f" {icons.check}", style=f"bold {palette.primary}")
            btn = Button(
                label,
                id=bid,
                classes="subject-row-btn" + (" -active" if is_act else ""),
            )
            container.mount(btn)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "sub-add-btn":
            self.post_message(self.AddSubjectRequested())
        elif bid == "sub-countdown-btn":
            self.post_message(self.ToggleCountdownRequested())
        elif bid in self._row_map:
            self.post_message(self.SubjectSelected(self._row_map[bid]))


class CountdownCard(Vertical):
    """Toggleable exam/deadline countdown bento card."""

    class ManageCountdownsRequested(Message):
        pass

    def __init__(self, *, id: str | None = None) -> None:
        super().__init__(id=id, classes="bento-card")

    def compose(self) -> ComposeResult:
        icons = get_icons()
        with Horizontal(classes="card-header-row"):
            yield Static(f"{icons.bolt} COUNTDOWN", classes="card-title")
            yield Static("", classes="flex-spacer")
            yield Button(f"{icons.plus} Manage", id="cd-manage-btn", classes="pill-btn")
        yield Static("", id="countdown-body")

    def update_data(
        self,
        *,
        items: list[CountdownItem],
        today: date,
        palette: ThemePalette,
    ) -> None:
        pal = palette
        txt = Text()
        if not items:
            txt.append("No deadlines added yet. Press [c] or Manage to add one.", style=pal.text_muted)
        else:
            for idx, item in enumerate(items[:4]):
                if idx > 0:
                    txt.append("\n")
                delta = (item.target_date - today).days
                txt.append(f"{item.title:<22}", style=pal.foreground)
                if delta == 0:
                    txt.append(" D-DAY · TODAY ", style=f"bold {pal.background} on {pal.success}")
                elif delta > 0:
                    txt.append(f" {delta}d left", style=f"bold {pal.primary}")
                    txt.append(f" ({item.target_date.strftime('%b %d')})", style=pal.text_muted)
                else:
                    txt.append(f" Passed ({abs(delta)}d ago)", style=pal.text_muted)
        self.query_one("#countdown-body", Static).update(txt)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cd-manage-btn":
            self.post_message(self.ManageCountdownsRequested())

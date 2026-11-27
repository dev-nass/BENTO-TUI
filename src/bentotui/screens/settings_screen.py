"""Settings modal for custom study hours, breaks, Reverse tiers, and Daily Goal."""

from __future__ import annotations

from dataclasses import replace

from textual.app import ComposeResult
from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Static, Switch

from bentotui.duration import format_hhmm_input, parse_duration_minutes
from bentotui.icons import get_icons
from bentotui.models import ReverseTier, TimerSettings


class SettingsModal(ModalScreen[TimerSettings | None]):
    """Modal dialog for editing timer durations, reverse tiers, and daily goals."""

    BINDINGS = [
        ("escape", "cancel", "Cancel"),
    ]

    def __init__(self, current: TimerSettings) -> None:
        super().__init__()
        self.current = current

    def compose(self) -> ComposeResult:
        icons = get_icons()
        s = self.current
        with Vertical(id="settings-dialog", classes="modal-dialog"):
            with Horizontal(classes="modal-header"):
                yield Static(f"{icons.gear} TIMER & STUDY SETTINGS", classes="modal-title")
                yield Static("Supports minutes (90m), hours (2h / 1h30m), or HH:MM (1:30)", classes="modal-subtitle")

            with VerticalScroll(id="settings-scroll"):
                yield Static("CLASSIC POMODORO & STUDY GOAL", classes="section-label")
                with Grid(classes="form-grid"):
                    yield Label("Study Duration:", classes="form-label")
                    yield Input(format_hhmm_input(s.work_minutes), id="in-work", placeholder="e.g. 25m, 1h30m, 2h")

                    yield Label("Short Break:", classes="form-label")
                    yield Input(format_hhmm_input(s.short_break_minutes), id="in-short", placeholder="e.g. 5m, 10m")

                    yield Label("Long Break:", classes="form-label")
                    yield Input(format_hhmm_input(s.long_break_minutes), id="in-long", placeholder="e.g. 15m, 30m")

                    yield Label("Long Break Cycles:", classes="form-label")
                    yield Input(str(s.long_break_interval), id="in-interval", placeholder="e.g. 4")

                    yield Label("Daily Goal (default h):", classes="form-label")
                    yield Input(format_hhmm_input(s.daily_goal_minutes), id="in-goal", placeholder="e.g. 4h, 3h30m, 240m")

                yield Static("REVERSE TIMER (FLOW MODE)", classes="section-label")
                with Grid(classes="form-grid"):
                    yield Label("Max Work Cap:", classes="form-label")
                    yield Input(format_hhmm_input(s.reverse_max_minutes), id="in-rev-max", placeholder="e.g. 60m, 2h")

                yield Static("Earned Break Tiers (work min-max -> break min)", classes="hint-label")
                for idx, tier in enumerate(s.reverse_tiers[:5]):
                    with Horizontal(classes="tier-row"):
                        yield Label(f"Tier {idx + 1}:", classes="tier-idx")
                        yield Input(str(tier.min_minutes), id=f"tier-min-{idx}", classes="tier-input")
                        yield Label("to", classes="tier-sep")
                        yield Input(str(tier.max_minutes), id=f"tier-max-{idx}", classes="tier-input")
                        yield Label("m ->", classes="tier-sep")
                        yield Input(str(tier.break_minutes), id=f"tier-brk-{idx}", classes="tier-input")
                        yield Label("m break", classes="tier-sep")

                yield Static("BEHAVIOR & ALERTS", classes="section-label")
                with Horizontal(classes="switch-row"):
                    yield Label("Auto-start next phase", classes="switch-label")
                    yield Switch(value=s.auto_start, id="sw-autostart")
                    yield Label("Mute alerts", classes="switch-label")
                    yield Switch(value=s.muted, id="sw-muted")

            yield Static("", id="settings-error", classes="form-error")
            with Horizontal(classes="modal-footer"):
                yield Button("Cancel [Esc]", id="settings-cancel", classes="ghost-cta")
                yield Button(f"{icons.check} Save Changes", id="settings-save", classes="primary-cta")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "settings-cancel":
            self.dismiss(None)
        elif event.button.id == "settings-save":
            self._save()

    def _save(self) -> None:
        err = self.query_one("#settings-error", Static)
        try:
            work_m = parse_duration_minutes(self.query_one("#in-work", Input).value, default_unit="m", minimum=1, maximum=720)
            short_m = parse_duration_minutes(self.query_one("#in-short", Input).value, default_unit="m", minimum=1, maximum=180)
            long_m = parse_duration_minutes(self.query_one("#in-long", Input).value, default_unit="m", minimum=1, maximum=240)
            interval = int(self.query_one("#in-interval", Input).value.strip())
            if not (1 <= interval <= 12):
                raise ValueError("Long Break Interval must be between 1 and 12.")
            goal_m = parse_duration_minutes(self.query_one("#in-goal", Input).value, default_unit="h", minimum=15, maximum=960)
            rev_max_m = parse_duration_minutes(self.query_one("#in-rev-max", Input).value, default_unit="m", minimum=15, maximum=720)

            tiers: list[ReverseTier] = []
            for idx in range(len(self.current.reverse_tiers[:5])):
                tmin = int(self.query_one(f"#tier-min-{idx}", Input).value.strip())
                tmax = int(self.query_one(f"#tier-max-{idx}", Input).value.strip())
                tbrk = int(self.query_one(f"#tier-brk-{idx}", Input).value.strip())
                if tmin < 1 or tmax < tmin or tbrk < 1:
                    raise ValueError(f"Tier {idx + 1} requires 1 <= min <= max and break >= 1.")
                tiers.append(ReverseTier(min_minutes=tmin, max_minutes=tmax, break_minutes=tbrk))

            tiers.sort(key=lambda t: t.min_minutes)
            auto_start = self.query_one("#sw-autostart", Switch).value
            muted = self.query_one("#sw-muted", Switch).value
        except ValueError as exc:
            err.update(f"! {exc}")
            return

        updated = replace(
            self.current,
            work_minutes=work_m,
            short_break_minutes=short_m,
            long_break_minutes=long_m,
            long_break_interval=interval,
            daily_goal_minutes=goal_m,
            reverse_max_minutes=rev_max_m,
            reverse_tiers=tiers,
            auto_start=auto_start,
            muted=muted,
        )
        self.dismiss(updated)

    def action_cancel(self) -> None:
        self.dismiss(None)

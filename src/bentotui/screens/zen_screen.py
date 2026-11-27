"""Fullscreen distraction-free Zen Timer screen."""

from __future__ import annotations

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Center, Horizontal, Middle, Vertical
from textual.screen import Screen
from textual.widgets import Button, Static

from bentotui.duration import compute_earned_break, format_clock
from bentotui.icons import get_icons
from bentotui.widgets.timer_card import TimerViewState
from bentotui.widgets.timer_digits import render_big_clock, render_fractional_bar


class ZenScreen(Screen[None]):
    """Minimal fullscreen timer view synchronized with the main dashboard."""

    BINDINGS = [
        ("escape,z", "exit_zen", "Exit Zen"),
        ("space", "toggle_timer", "Start / Pause"),
        ("r", "reset_timer", "Reset"),
    ]

    def compose(self) -> ComposeResult:
        icons = get_icons()
        with Middle(id="zen-middle"):
            with Center():
                with Vertical(id="zen-container"):
                    yield Static("", id="zen-status")
                    with Center(id="zen-clock-wrap"):
                        yield Static("", id="zen-clock")
                    yield Static("", id="zen-subject")
                    yield Static("", id="zen-progress")
                    with Horizontal(id="zen-actions"):
                        yield Button(f"{icons.play} Start / Pause [Space]", id="zen-start-btn", classes="primary-cta")
                        yield Button("Exit Zen [Esc]", id="zen-exit-btn", classes="ghost-cta")

    def on_mount(self) -> None:
        self.app.sync_views()  # type: ignore[attr-defined]

    def update_state(self, state: TimerViewState) -> None:
        icons = get_icons()
        pal = state.palette
        is_break = state.phase in ("short_break", "long_break")
        is_classic = state.timer_style == "classic"

        if state.status == "paused":
            label, col = "PAUSED", pal.warning
        elif state.status == "running":
            if state.phase == "short_break":
                label, col = "SHORT BREAK", pal.success
            elif state.phase == "long_break":
                label, col = "LONG BREAK", pal.success
            else:
                label, col = ("FOCUS TIME" if is_classic else "WORKING TIME"), pal.primary
        else:
            label = "READY TO FOCUS" if is_classic else "READY TO START"
            col = pal.text_secondary

        status_txt = Text()
        status_txt.append(f"{icons.dot} {label}", style=f"bold {col}")
        if not is_classic:
            earned = compute_earned_break(state.elapsed_seconds, state.settings.reverse_tiers)
            status_txt.append(f"   ·   Break Earned: {earned}m", style=pal.success if earned else pal.text_muted)
        self.query_one("#zen-status", Static).update(status_txt)

        digit_col = pal.success if (is_break and state.status == "running") else (
            pal.primary if state.status == "running" else pal.foreground
        )
        colon_col = pal.text_muted if state.status != "running" else digit_col
        self.query_one("#zen-clock", Static).update(
            render_big_clock(format_clock(state.display_seconds), digit_color=digit_col, colon_color=colon_col)
        )

        sub_txt = Text()
        if state.active_subject:
            sub_txt.append(f"{icons.tag} {state.active_subject.name}", style=f"bold {state.active_subject.color}")
        else:
            sub_txt.append(f"{icons.tag} General Focus", style=pal.text_muted)
        self.query_one("#zen-subject", Static).update(sub_txt)

        total = max(1, state.total_seconds)
        frac = max(0.0, min(1.0, state.elapsed_seconds / total))
        fill_col = pal.success if is_break else pal.primary
        bar = render_fractional_bar(frac, 44, fill_color=fill_col, track_color=pal.heatmap_levels[0])
        bar.append(f"  {round(frac * 100):3d}%", style=f"bold {pal.foreground}")
        self.query_one("#zen-progress", Static).update(bar)

        btn = self.query_one("#zen-start-btn", Button)
        if state.status == "running":
            btn.label = f"{icons.pause} Pause [Space]"
        elif state.status == "paused":
            btn.label = f"{icons.play} Resume [Space]"
        else:
            btn.label = f"{icons.play} Start [Space]"

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "zen-exit-btn":
            self.action_exit_zen()
        elif event.button.id == "zen-start-btn":
            self.action_toggle_timer()

    def action_exit_zen(self) -> None:
        self.dismiss(None)

    def action_toggle_timer(self) -> None:
        self.app.action_toggle_timer()  # type: ignore[attr-defined]

    def action_reset_timer(self) -> None:
        self.app.action_reset_timer()  # type: ignore[attr-defined]

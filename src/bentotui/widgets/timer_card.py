"""Hero Pomodoro Timer bento card supporting Classic and Reverse modes."""

from __future__ import annotations

from dataclasses import dataclass

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Center, Horizontal, Vertical
from textual.message import Message
from textual.widgets import Button, Static

from bentotui.duration import compute_earned_break, format_clock, format_human_minutes, next_break_tier
from bentotui.icons import get_icons
from bentotui.models import Subject, TimerSettings
from bentotui.themes import ThemePalette, get_palette
from bentotui.widgets.timer_digits import render_big_clock, render_fractional_bar


@dataclass(frozen=True, slots=True)
class TimerViewState:
    """Snapshot passed into TimerCard and ZenScreen to keep both views synchronized."""

    timer_style: str         # "classic" | "reverse"
    phase: str               # "study" | "short_break" | "long_break"
    status: str              # "idle" | "running" | "paused"
    display_seconds: int
    total_seconds: int       # target seconds in classic, max seconds in reverse
    elapsed_seconds: int     # elapsed in current phase
    cycle_index: int         # 1..long_break_interval
    settings: TimerSettings
    active_subject: Subject | None
    palette: ThemePalette
    compact_clock: bool = False


class TimerCard(Vertical):
    """Bentodoro-inspired hero timer card with Classic & Reverse modes."""

    class ToggleStartPause(Message):
        pass

    class StopAndSave(Message):
        pass

    class ResetTimer(Message):
        pass

    class SwitchStyle(Message):
        def __init__(self, style: str) -> None:
            self.style = style
            super().__init__()

    class SwitchPhase(Message):
        def __init__(self, phase: str) -> None:
            self.phase = phase
            super().__init__()

    class ApplyPreset(Message):
        def __init__(self, work_min: int, short_min: int, long_min: int) -> None:
            self.work_min = work_min
            self.short_min = short_min
            self.long_min = long_min
            super().__init__()

    class CycleSubject(Message):
        pass

    class ToggleAutoStart(Message):
        pass

    class ToggleMute(Message):
        pass

    class OpenSettings(Message):
        pass

    class OpenZen(Message):
        pass

    def __init__(self, *, id: str | None = None) -> None:
        super().__init__(id=id, classes="bento-card")

    def compose(self) -> ComposeResult:
        icons = get_icons()
        with Horizontal(classes="card-header-row"):
            yield Static(f"{icons.timer} TIMER", id="timer-title", classes="card-title")
            with Horizontal(id="timer-style-group"):
                yield Button("Classic", id="mode-classic", classes="seg-btn")
                yield Button("Reverse", id="mode-reverse", classes="seg-btn")
            yield Static("", classes="flex-spacer")
            yield Button("Auto: OFF", id="timer-auto-btn", classes="pill-btn")
            yield Button(icons.volume_on, id="timer-mute-btn", classes="icon-btn")
            yield Button(icons.gear, id="timer-gear-btn", classes="icon-btn")
            yield Button(icons.expand, id="timer-zen-btn", classes="icon-btn")

        with Horizontal(id="timer-phase-row"):
            yield Button("Study", id="phase-study", classes="seg-btn")
            yield Button("Short", id="phase-short", classes="seg-btn")
            yield Button("Long", id="phase-long", classes="seg-btn")
            yield Static("", classes="flex-spacer")
            yield Static("", id="timer-cycle-badge")

        with Horizontal(id="timer-reverse-row"):
            yield Static("", id="reverse-earned-badge")
            yield Static("", classes="flex-spacer")
            yield Static("", id="reverse-hint-badge")

        yield Static("", id="timer-status-badge")
        with Center(id="timer-clock-wrap"):
            yield Static("", id="timer-clock")
        with Horizontal(id="timer-subject-row"):
            yield Button("", id="timer-subject-btn", classes="pill-btn")

        yield Static("", id="timer-progress-row")
        yield Static("", id="timer-bento-row")

        with Horizontal(id="timer-presets-row"):
            yield Button("1:25/5", id="preset-1", classes="preset-btn")
            yield Button("2:50/10", id="preset-2", classes="preset-btn")
            yield Button("3:90/20", id="preset-3", classes="preset-btn")
            yield Button("4:2h/30", id="preset-4", classes="preset-btn")
            yield Button("s:Edit", id="preset-custom", classes="preset-btn")

        with Horizontal(id="timer-actions-row"):
            yield Button(f"{icons.play} Start [Space]", id="timer-start-btn", classes="primary-cta")
            yield Button(f"{icons.stop} Stop & Save [x]", id="timer-stop-btn", classes="secondary-cta")
            yield Button(f"{icons.reset} Reset [R]", id="timer-reset-btn", classes="ghost-cta")

    def update_state(self, state: TimerViewState) -> None:
        icons = get_icons()
        pal = state.palette
        is_classic = state.timer_style == "classic"
        is_break = state.phase in ("short_break", "long_break")

        # Mode switch pills
        classic_btn = self.query_one("#mode-classic", Button)
        reverse_btn = self.query_one("#mode-reverse", Button)
        classic_btn.set_class(is_classic, "-active")
        reverse_btn.set_class(not is_classic, "-active")

        # Toggle visibility between Classic phase strip and Reverse info strip
        phase_row = self.query_one("#timer-phase-row", Horizontal)
        reverse_row = self.query_one("#timer-reverse-row", Horizontal)
        phase_row.display = is_classic
        reverse_row.display = not is_classic

        if is_classic:
            self.query_one("#phase-study", Button).set_class(state.phase == "study", "-active")
            self.query_one("#phase-short", Button).set_class(state.phase == "short_break", "-active-break")
            self.query_one("#phase-long", Button).set_class(state.phase == "long_break", "-active-break")
            cycle_text = Text()
            cycle_text.append(
                f"Cycle {state.cycle_index}/{state.settings.long_break_interval}",
                style=pal.text_secondary,
            )
            self.query_one("#timer-cycle-badge", Static).update(cycle_text)
        else:
            earned = compute_earned_break(state.elapsed_seconds, state.settings.reverse_tiers)
            earned_txt = Text()
            earned_txt.append("Break Earned: ", style=pal.text_secondary)
            earned_txt.append(f"{earned}m", style=f"bold {pal.success if earned > 0 else pal.text_muted}")
            earned_txt.append(f"  ·  Max {format_human_minutes(state.settings.reverse_max_minutes)}", style=pal.text_muted)
            self.query_one("#reverse-earned-badge", Static).update(earned_txt)

            upcoming = next_break_tier(state.elapsed_seconds, state.settings.reverse_tiers)
            hint_txt = Text()
            if upcoming:
                hint_txt.append(
                    f"Next: {upcoming.min_minutes}m -> {upcoming.break_minutes}m break",
                    style=pal.text_muted,
                )
            else:
                hint_txt.append("Max break tier unlocked", style=pal.success)
            self.query_one("#reverse-hint-badge", Static).update(hint_txt)

        # Top utility buttons
        auto_btn = self.query_one("#timer-auto-btn", Button)
        auto_btn.label = f"Auto: {'ON' if state.settings.auto_start else 'OFF'}"
        auto_btn.set_class(state.settings.auto_start, "-active")

        mute_btn = self.query_one("#timer-mute-btn", Button)
        mute_btn.label = icons.volume_off if state.settings.muted else icons.volume_on

        # Status badge
        if state.status == "paused":
            badge_label = "PAUSED"
            badge_color = pal.warning
        elif state.status == "running":
            if state.phase == "short_break":
                badge_label = "SHORT BREAK"
                badge_color = pal.success
            elif state.phase == "long_break":
                badge_label = "LONG BREAK"
                badge_color = pal.success
            elif is_classic:
                badge_label = "FOCUS TIME"
                badge_color = pal.primary
            else:
                badge_label = "WORKING TIME"
                badge_color = pal.primary
        else:
            if state.phase == "short_break":
                badge_label = "READY FOR SHORT BREAK"
                badge_color = pal.text_secondary
            elif state.phase == "long_break":
                badge_label = "READY FOR LONG BREAK"
                badge_color = pal.text_secondary
            else:
                badge_label = "READY TO FOCUS" if is_classic else "READY TO START"
                badge_color = pal.text_secondary

        status_txt = Text()
        status_txt.append(f"{icons.dot} {badge_label}", style=f"bold {badge_color}")
        self.query_one("#timer-status-badge", Static).update(status_txt)

        # Hero big block digits
        digit_color = pal.success if (is_break and state.status == "running") else (
            pal.primary if state.status == "running" else pal.foreground
        )
        colon_color = pal.text_muted if state.status != "running" else digit_color
        clock_str = format_clock(state.display_seconds)
        self.query_one("#timer-clock", Static).update(
            render_big_clock(
                clock_str,
                digit_color=digit_color,
                colon_color=colon_color,
                compact=state.compact_clock,
            )
        )

        # Active subject button
        sub_btn = self.query_one("#timer-subject-btn", Button)
        if state.active_subject:
            sub_btn.label = f"{icons.tag} {state.active_subject.name}  [switch: ]]"
        else:
            sub_btn.label = f"{icons.tag} Subject: General  [switch: ]]"

        # Progress bar & 5-stage bento milestones
        total = max(1, state.total_seconds)
        fraction = max(0.0, min(1.0, state.elapsed_seconds / total))
        pct = round(fraction * 100)
        fill_color = pal.success if is_break else pal.primary
        track_color = pal.heatmap_levels[0]

        prog_w = max(22, min(42, (self.size.width or 56) - 14))
        prog_line = Text()
        prog_line.append_text(
            render_fractional_bar(fraction, prog_w, fill_color=fill_color, track_color=track_color)
        )
        prog_line.append(f"  {pct:3d}%", style=f"bold {pal.foreground}")
        self.query_one("#timer-progress-row", Static).update(prog_line)

        # 5-stage bento progression strip
        completed_stages = int(fraction * 5)
        bento = Text()
        bento.append("Bento: ", style=pal.text_muted)
        for stage_idx in range(5):
            if stage_idx < completed_stages:
                bento.append(f"{icons.block_filled} ", style=f"bold {fill_color}")
            elif stage_idx == completed_stages and state.status == "running" and fraction > 0:
                bento.append(f"{icons.diamond} ", style=f"bold {pal.secondary}")
            else:
                bento.append(f"{icons.block_filled} ", style=track_color)
        if is_classic:
            target_mins = round(state.total_seconds / 60)
            bento.append(f" · Target {format_human_minutes(target_mins)}", style=pal.text_muted)
        else:
            bento.append(f" · {completed_stages}/5 blocks", style=pal.text_muted)
        self.query_one("#timer-bento-row", Static).update(bento)

        # Preset highlights
        presets = [
            ("preset-1", 25, 5),
            ("preset-2", 50, 10),
            ("preset-3", 90, 20),
            ("preset-4", 120, 30),
        ]
        matched_any = False
        for pid, pw, ps in presets:
            pbtn = self.query_one(f"#{pid}", Button)
            is_match = (
                is_classic
                and state.settings.work_minutes == pw
                and state.settings.short_break_minutes == ps
            )
            matched_any = matched_any or is_match
            pbtn.set_class(is_match, "-active")
        self.query_one("#preset-custom", Button).set_class(is_classic and not matched_any, "-active")

        # Action buttons
        start_btn = self.query_one("#timer-start-btn", Button)
        if state.status == "running":
            start_btn.label = f"{icons.pause} Pause [Space]"
        elif state.status == "paused":
            start_btn.label = f"{icons.play} Resume [Space]"
        else:
            start_btn.label = f"{icons.play} Start [Space]"

        stop_btn = self.query_one("#timer-stop-btn", Button)
        can_stop_save = (
            state.status in ("running", "paused")
            and state.phase == "study"
            and (not is_classic or state.elapsed_seconds >= 60)
        )
        stop_btn.disabled = not can_stop_save
        stop_btn.display = (not is_classic) or can_stop_save

        reset_btn = self.query_one("#timer-reset-btn", Button)
        reset_btn.disabled = state.status == "idle" and state.elapsed_seconds == 0

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "timer-start-btn":
            self.post_message(self.ToggleStartPause())
        elif bid == "timer-stop-btn":
            self.post_message(self.StopAndSave())
        elif bid == "timer-reset-btn":
            self.post_message(self.ResetTimer())
        elif bid == "mode-classic":
            self.post_message(self.SwitchStyle("classic"))
        elif bid == "mode-reverse":
            self.post_message(self.SwitchStyle("reverse"))
        elif bid == "phase-study":
            self.post_message(self.SwitchPhase("study"))
        elif bid == "phase-short":
            self.post_message(self.SwitchPhase("short_break"))
        elif bid == "phase-long":
            self.post_message(self.SwitchPhase("long_break"))
        elif bid == "preset-1":
            self.post_message(self.ApplyPreset(25, 5, 15))
        elif bid == "preset-2":
            self.post_message(self.ApplyPreset(50, 10, 20))
        elif bid == "preset-3":
            self.post_message(self.ApplyPreset(90, 20, 30))
        elif bid == "preset-4":
            self.post_message(self.ApplyPreset(120, 30, 45))
        elif bid == "preset-custom" or bid == "timer-gear-btn":
            self.post_message(self.OpenSettings())
        elif bid == "timer-subject-btn":
            self.post_message(self.CycleSubject())
        elif bid == "timer-auto-btn":
            self.post_message(self.ToggleAutoStart())
        elif bid == "timer-mute-btn":
            self.post_message(self.ToggleMute())
        elif bid == "timer-zen-btn":
            self.post_message(self.OpenZen())

"""Compact modals: Manual Session Log, Subject Manager, Countdowns, Theme Switcher, and Help."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Select, Static

from bentotui.duration import parse_duration_minutes
from bentotui.git_sync import GitSyncResult, GitSyncStatus
from bentotui.icons import get_icons
from bentotui.models import CountdownItem, Subject
from bentotui.themes import THEME_ORDER, THEMES, ThemePalette


@dataclass(slots=True)
class ManualLogPayload:
    started_at: datetime
    ended_at: datetime
    duration_minutes: int
    break_minutes: int
    subject_id: int | None
    note: str


class ManualLogModal(ModalScreen[ManualLogPayload | None]):
    """Modal for logging a past or offline study session directly into the heatmap."""

    BINDINGS = [("escape", "cancel", "Cancel")]

    def __init__(self, target_date: date, subjects: list[Subject], active_subject_id: int | None) -> None:
        super().__init__()
        self.target_date = target_date
        self.subjects = subjects
        self.active_subject_id = active_subject_id

    def compose(self) -> ComposeResult:
        icons = get_icons()
        options: list[tuple[str, int]] = [("General (Untagged)", -1)] + [
            (s.name, s.id) for s in self.subjects
        ]
        default_sub = self.active_subject_id if self.active_subject_id is not None else -1
        with Vertical(id="manual-dialog", classes="modal-dialog"):
            yield Static(f"{icons.plus} LOG STUDY SESSION", classes="modal-title")
            yield Static("Add a completed or offline study block to your local heatmap", classes="modal-subtitle")
            with Grid(classes="form-grid"):
                yield Label("Date (YYYY-MM-DD):", classes="form-label")
                yield Input(self.target_date.isoformat(), id="ml-date")

                yield Label("Start Time (HH:MM):", classes="form-label")
                yield Input(datetime.now().strftime("%H:%M"), id="ml-time")

                yield Label("Study Duration:", classes="form-label")
                yield Input("1h", id="ml-dur", placeholder="e.g. 45m, 1h30m, 01:30")

                yield Label("Break Duration:", classes="form-label")
                yield Input("10m", id="ml-break", placeholder="e.g. 0m, 10m")

                yield Label("Subject:", classes="form-label")
                yield Select(options, value=default_sub, id="ml-subject", allow_blank=False)

                yield Label("Note (optional):", classes="form-label")
                yield Input("", id="ml-note", placeholder="Chapter 4, problem set...")

            yield Static("", id="ml-error", classes="form-error")
            with Horizontal(classes="modal-footer"):
                yield Button("Cancel [Esc]", id="ml-cancel", classes="ghost-cta")
                yield Button(f"{icons.check} Add to Heatmap", id="ml-save", classes="primary-cta")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "ml-cancel":
            self.dismiss(None)
        elif event.button.id == "ml-save":
            self._submit()

    def _submit(self) -> None:
        err = self.query_one("#ml-error", Static)
        try:
            d = date.fromisoformat(self.query_one("#ml-date", Input).value.strip())
            t_parts = self.query_one("#ml-time", Input).value.strip().split(":")
            if len(t_parts) != 2:
                raise ValueError("Start Time must be HH:MM (e.g. 14:30).")
            start_t = time(hour=int(t_parts[0]), minute=int(t_parts[1]))
            dur_m = parse_duration_minutes(self.query_one("#ml-dur", Input).value, default_unit="m", minimum=1, maximum=720)
            brk_raw = self.query_one("#ml-break", Input).value.strip()
            brk_m = 0 if brk_raw in ("", "0", "0m") else parse_duration_minutes(brk_raw, default_unit="m", minimum=0, maximum=240)
            sub_val = self.query_one("#ml-subject", Select).value
            sub_id = None if (sub_val in (None, -1, Select.BLANK)) else int(sub_val)
            note = self.query_one("#ml-note", Input).value.strip()
        except ValueError as exc:
            err.update(f"! {exc}")
            return

        start_dt = datetime.combine(d, start_t)
        self.dismiss(
            ManualLogPayload(
                started_at=start_dt,
                ended_at=start_dt + timedelta(minutes=dur_m),
                duration_minutes=dur_m,
                break_minutes=brk_m,
                subject_id=sub_id,
                note=note,
            )
        )

    def action_cancel(self) -> None:
        self.dismiss(None)


class SubjectModal(ModalScreen[bool]):
    """Modal for creating and managing study subjects."""

    BINDINGS = [("escape", "close", "Close")]

    def __init__(self, subjects: list[Subject], palette: ThemePalette, *, on_add, on_delete) -> None:
        super().__init__()
        self.subjects = subjects
        self.palette = palette
        self.on_add = on_add
        self.on_delete = on_delete
        self.selected_color = palette.subject_swatches[0]
        self._del_map: dict[str, int] = {}
        self._render_gen: int = 0

    def compose(self) -> ComposeResult:
        icons = get_icons()
        with Vertical(id="subject-dialog", classes="modal-dialog"):
            yield Static(f"{icons.book} MANAGE SUBJECTS", classes="modal-title")
            yield Static("Tag study sessions by subject and filter your heatmap", classes="modal-subtitle")

            with Grid(classes="form-grid"):
                yield Label("Subject Name:", classes="form-label")
                yield Input("", id="sub-name-in", placeholder="e.g. Operating Systems")

                yield Label("Accent Color:", classes="form-label")
                with Horizontal(id="sub-swatches"):
                    for idx, col in enumerate(self.palette.subject_swatches):
                        yield Button(f"{icons.dot}", id=f"swatch-{idx}", classes="swatch-btn")

            yield Static("", id="sub-error", classes="form-error")
            with Horizontal(classes="modal-footer"):
                yield Button(f"{icons.plus} Add Subject", id="sub-create-btn", classes="primary-cta")

            yield Static("EXISTING SUBJECTS", classes="section-label")
            yield VerticalScroll(id="sub-manage-list")
            with Horizontal(classes="modal-footer"):
                yield Button("Done [Esc]", id="sub-done-btn", classes="ghost-cta")

    def on_mount(self) -> None:
        self._refresh_swatches()
        self._refresh_list()

    def _refresh_swatches(self) -> None:
        icons = get_icons()
        for idx, col in enumerate(self.palette.subject_swatches):
            btn = self.query_one(f"#swatch-{idx}", Button)
            is_sel = col == self.selected_color
            btn.label = Text(f" {icons.check if is_sel else icons.dot} ", style=f"bold {col}")
            btn.set_class(is_sel, "-active")

    def _refresh_list(self) -> None:
        icons = get_icons()
        self._render_gen += 1
        gen = self._render_gen
        container = self.query_one("#sub-manage-list", VerticalScroll)
        container.remove_children()
        self._del_map.clear()
        if not self.subjects:
            container.mount(Static("No custom subjects created yet.", classes="hint-label"))
            return
        for s in self.subjects:
            bid = f"del-sub-{gen}-{s.id}"
            self._del_map[bid] = s.id
            row = Horizontal(
                Static(Text(f"{icons.dot} {s.name}", style=s.color), classes="history-item-text"),
                Button("Delete", id=bid, classes="danger-mini-btn"),
                classes="history-row",
            )
            container.mount(row)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "sub-done-btn":
            self.dismiss(True)
        elif bid.startswith("swatch-"):
            idx = int(bid.split("-")[1])
            self.selected_color = self.palette.subject_swatches[idx]
            self._refresh_swatches()
        elif bid == "sub-create-btn":
            name = self.query_one("#sub-name-in", Input).value.strip()
            err = self.query_one("#sub-error", Static)
            try:
                created = self.on_add(name, self.selected_color)
                self.subjects.append(created)
                self.query_one("#sub-name-in", Input).value = ""
                err.update("")
                self._refresh_list()
            except Exception as exc:
                err.update(f"! {exc}")
        elif bid in self._del_map:
            sid = self._del_map[bid]
            self.on_delete(sid)
            self.subjects = [s for s in self.subjects if s.id != sid]
            self._refresh_list()

    def action_close(self) -> None:
        self.dismiss(True)


class CountdownModal(ModalScreen[bool]):
    """Modal for adding and removing exam/deadline countdowns."""

    BINDINGS = [("escape", "close", "Close")]

    def __init__(self, items: list[CountdownItem], *, on_add, on_delete) -> None:
        super().__init__()
        self.items = items
        self.on_add = on_add
        self.on_delete = on_delete
        self._del_map: dict[str, int] = {}
        self._render_gen: int = 0

    def compose(self) -> ComposeResult:
        icons = get_icons()
        with Vertical(id="countdown-dialog", classes="modal-dialog"):
            yield Static(f"{icons.bolt} EXAM & DEADLINE COUNTDOWNS", classes="modal-title")
            with Grid(classes="form-grid"):
                yield Label("Title:", classes="form-label")
                yield Input("", id="cd-title-in", placeholder="e.g. Calculus Final")
                yield Label("Date (YYYY-MM-DD):", classes="form-label")
                yield Input((date.today() + timedelta(days=7)).isoformat(), id="cd-date-in")

            yield Static("", id="cd-error", classes="form-error")
            with Horizontal(classes="modal-footer"):
                yield Button(f"{icons.plus} Add Deadline", id="cd-add-btn", classes="primary-cta")

            yield VerticalScroll(id="cd-list")
            with Horizontal(classes="modal-footer"):
                yield Button("Done [Esc]", id="cd-done-btn", classes="ghost-cta")

    def on_mount(self) -> None:
        self._refresh_list()

    def _refresh_list(self) -> None:
        self._render_gen += 1
        gen = self._render_gen
        container = self.query_one("#cd-list", VerticalScroll)
        container.remove_children()
        self._del_map.clear()
        if not self.items:
            container.mount(Static("No countdowns configured.", classes="hint-label"))
            return
        for item in self.items:
            bid = f"del-cd-{gen}-{item.id}"
            self._del_map[bid] = item.id
            row = Horizontal(
                Static(f"{item.title}  ({item.target_date.isoformat()})", classes="history-item-text"),
                Button("Delete", id=bid, classes="danger-mini-btn"),
                classes="history-row",
            )
            container.mount(row)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "cd-done-btn":
            self.dismiss(True)
        elif bid == "cd-add-btn":
            err = self.query_one("#cd-error", Static)
            try:
                title = self.query_one("#cd-title-in", Input).value.strip()
                target = date.fromisoformat(self.query_one("#cd-date-in", Input).value.strip())
                created = self.on_add(title, target)
                self.items.append(created)
                self.items.sort(key=lambda c: c.target_date)
                self.query_one("#cd-title-in", Input).value = ""
                err.update("")
                self._refresh_list()
            except Exception as exc:
                err.update(f"! {exc}")
        elif bid in self._del_map:
            cid = self._del_map[bid]
            self.on_delete(cid)
            self.items = [c for c in self.items if c.id != cid]
            self._refresh_list()

    def action_close(self) -> None:
        self.dismiss(True)


class ThemeModal(ModalScreen[str | None]):
    """Live theme switcher displaying Bentodoro-inspired palette swatches."""

    BINDINGS = [("escape", "cancel", "Close")]

    def __init__(self, current_key: str, active_palette: ThemePalette, *, on_preview) -> None:
        super().__init__()
        self.initial_key = current_key
        self.selected_key = current_key
        self.active_palette = active_palette
        self.on_preview = on_preview

    def compose(self) -> ComposeResult:
        icons = get_icons()
        with Vertical(id="theme-dialog", classes="modal-dialog"):
            yield Static(f"{icons.palette} APPEARANCE THEMES", classes="modal-title")
            yield Static("Select a palette to preview immediately across your bento grid", classes="modal-subtitle")
            for key in THEME_ORDER:
                pal = THEMES[key]
                lbl = self._build_label(key, pal)
                yield Button(lbl, id=f"th-{key}", classes="theme-choice-btn" + (" -active" if key == self.selected_key else ""))
            with Horizontal(classes="modal-footer"):
                yield Button("Cancel [Esc]", id="th-cancel", classes="ghost-cta")
                yield Button(f"{icons.check} Apply Theme", id="th-apply", classes="primary-cta")

    def _build_label(self, key: str, pal: ThemePalette) -> Text:
        icons = get_icons()
        ui = self.active_palette
        lbl = Text()
        lbl.append(f"{pal.label:<17} ", style=f"bold {pal.primary if key == self.selected_key else ui.foreground}")
        for lv in pal.heatmap_levels:
            lbl.append(f"{icons.block_filled} ", style=lv)
        desc = pal.description if len(pal.description) <= 36 else pal.description[:35] + "…"
        lbl.append(f"  {desc}", style=ui.text_secondary)
        return lbl

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "th-cancel":
            self.on_preview(self.initial_key)
            self.dismiss(None)
        elif bid == "th-apply":
            self.dismiss(self.selected_key)
        elif bid.startswith("th-"):
            key = bid.removeprefix("th-")
            if key in THEMES:
                self.selected_key = key
                self.active_palette = THEMES[key]
                self.on_preview(key)
                for k in THEME_ORDER:
                    btn = self.query_one(f"#th-{k}", Button)
                    btn.label = self._build_label(k, THEMES[k])
                    btn.set_class(k == key, "-active")

    def action_cancel(self) -> None:
        self.on_preview(self.initial_key)
        self.dismiss(None)


class HelpModal(ModalScreen[None]):
    """Quick keybindings and Bentodoro feature guide."""

    BINDINGS = [("escape,question_mark", "close", "Close")]

    def compose(self) -> ComposeResult:
        icons = get_icons()
        with Vertical(id="help-dialog", classes="modal-dialog"):
            yield Static(f"{icons.timer} BENTOTUI KEYBOARD GUIDE", classes="modal-title")
            yield Static(
                "\n"
                "TIMER CONTROLS\n"
                "  Space          Start / Pause / Resume active timer\n"
                "  x              Stop & Save current work block (Reverse or >=1m Study)\n"
                "  R              Reset current timer phase\n"
                "  v              Switch Classic Pomodoro <-> Reverse Flow mode\n"
                "  1 / 2 / 3 / 4  Apply quick study/break presets (25/5, 50/10, 90/20, 2h/30m)\n"
                "  ] / [          Cycle active Subject tag\n"
                "  z              Toggle Fullscreen Zen Timer\n"
                "\n"
                "HEATMAP & ANALYTICS\n"
                "  h j k l / Arrows  Navigate heatmap cells (when focused)\n"
                "  Click cell        Inspect any day's study hours & subjects\n"
                "  w                 Cycle heatmap range (18w / 26w / 52w)\n"
                "  f                 Filter heatmap by Subject\n"
                "  a                 Log a manual / past study session\n"
                "  r                 Open 'Your Study Rhythm' deep analytics\n"
                "\n"
                "WORKSPACE & SETTINGS\n"
                "  s / t / n / c  Settings · Themes · Subjects · Countdowns\n"
                "  m              Mute / Unmute completion bell & notifications\n"
                "  q              Quit (prompts to sync & push DB changes to GitHub)\n",
                id="help-body",
            )
            with Horizontal(classes="modal-footer"):
                yield Button("Got it [Esc]", id="help-close", classes="primary-cta")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "help-close":
            self.dismiss(None)

    def action_close(self) -> None:
        self.dismiss(None)


class SyncExitModal(ModalScreen[str | None]):
    """Confirm committing and pushing modified SQLite heatmap data before exiting."""

    BINDINGS = [
        ("y", "confirm_sync", "Sync & Push"),
        ("n", "skip_sync", "Skip & Exit"),
        ("escape", "cancel_exit", "Cancel"),
    ]

    def __init__(
        self,
        status: GitSyncStatus,
        *,
        on_sync: Callable[[], Awaitable[GitSyncResult]],
    ) -> None:
        super().__init__()
        self.sync_status = status
        self.on_sync = on_sync
        self._syncing = False

    def _change_description(self) -> str:
        parts: list[str] = []
        if self.sync_status.has_uncommitted_changes:
            parts.append("uncommitted SQLite changes")
        if self.sync_status.unpushed_commits > 0:
            n = self.sync_status.unpushed_commits
            parts.append(f"{n} unpushed commit{'s' if n != 1 else ''}")
        return " & ".join(parts).capitalize() if parts else "Local changes detected"

    def compose(self) -> ComposeResult:
        icons = get_icons()
        target = self.sync_status.remote_label or self.sync_status.branch or "origin"
        with Vertical(id="sync-dialog", classes="modal-dialog"):
            yield Static(f"{icons.bolt} UNSYNCED HEATMAP DATA", classes="modal-title")
            yield Static(
                "Your SQLite database has changes not yet pushed to your GitHub repository.",
                classes="modal-subtitle",
            )
            yield Static(
                f"Database : {self.sync_status.db_rel_path}\n"
                f"Changes  : {self._change_description()}\n"
                f"Target   : {target}",
                id="sync-summary",
            )
            yield Static("", id="sync-progress")
            yield Static("", id="sync-error", classes="form-error")
            with Horizontal(classes="modal-footer"):
                yield Button("Cancel [Esc]", id="sync-cancel-btn", classes="ghost-cta")
                yield Button("Skip & Exit [n]", id="sync-skip-btn", classes="ghost-cta")
                yield Button(f"{icons.check} Sync & Push [y]", id="sync-push-btn", classes="primary-cta")

    def on_mount(self) -> None:
        self.query_one("#sync-push-btn", Button).focus()

    def _set_busy(self, busy: bool) -> None:
        self._syncing = busy
        for bid in ("#sync-cancel-btn", "#sync-skip-btn", "#sync-push-btn"):
            self.query_one(bid, Button).disabled = busy

    async def _run_sync(self) -> None:
        if self._syncing:
            return
        self._set_busy(True)
        self.query_one("#sync-error", Static).update("")
        self.query_one("#sync-progress", Static).update("Committing and pushing heatmap database...")
        result = await self.on_sync()
        if result.ok:
            self.dismiss("synced")
            return
        self.query_one("#sync-progress", Static).update("")
        self.query_one("#sync-error", Static).update(f"! {result.message}")
        self._set_busy(False)
        self.query_one("#sync-push-btn", Button).focus()

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "sync-push-btn":
            await self._run_sync()
        elif bid == "sync-skip-btn" and not self._syncing:
            self.dismiss("skip")
        elif bid == "sync-cancel-btn" and not self._syncing:
            self.dismiss(None)

    async def action_confirm_sync(self) -> None:
        await self._run_sync()

    def action_skip_sync(self) -> None:
        if not self._syncing:
            self.dismiss("skip")

    def action_cancel_exit(self) -> None:
        if not self._syncing:
            self.dismiss(None)

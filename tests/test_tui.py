"""End-to-end Textual Pilot integration tests for Bentotui."""

from __future__ import annotations

import asyncio
import subprocess
from datetime import date
from pathlib import Path

from bentotui.app import BentoTuiApp
from bentotui.git_sync import inspect_db_sync_status
from bentotui.screens.modals import HelpModal, ManualLogModal, SubjectModal, SyncExitModal, ThemeModal
from bentotui.screens.rhythm_screen import RhythmScreen
from bentotui.screens.settings_screen import SettingsModal
from bentotui.screens.zen_screen import ZenScreen
from bentotui.storage import SQLiteStore
from bentotui.widgets.heatmap_card import HeatmapGrid


def test_presets_modes_and_heatmap_navigation():
    async def run() -> None:
        app = BentoTuiApp(demo=True)
        async with app.run_test(size=(128, 40)) as pilot:
            await pilot.pause()

            # Preset 3 -> 90m study (1:30:00)
            await pilot.press("3")
            await pilot.pause()
            assert app.settings.work_minutes == 90
            assert app._target_seconds() == 90 * 60

            # Toggle to Reverse mode -> Classic mode
            await pilot.press("v")
            await pilot.pause()
            assert app.settings.timer_style == "reverse"
            await pilot.press("v")
            await pilot.pause()
            assert app.settings.timer_style == "classic"

            # Start, pause, reset
            await pilot.press("space")
            await pilot.pause()
            assert app.status == "running"
            await pilot.press("space")
            await pilot.pause()
            assert app.status == "paused"
            await pilot.press("R")
            await pilot.pause()
            assert app.status == "idle"

            # Heatmap cursor movement
            grid = app.query_one("#hm-grid", HeatmapGrid)
            grid.focus()
            initial_day = grid.selected_date
            assert initial_day == date.today()
            await pilot.press("h")
            await pilot.pause()
            assert grid.selected_date < initial_day

    asyncio.run(run())


def test_settings_manual_log_and_all_modals():
    async def run() -> None:
        app = BentoTuiApp(db_path=":memory:")
        async with app.run_test(size=(128, 40)) as pilot:
            await pilot.pause()

            # Settings modal: set custom 1h15m study & 5h daily goal
            await pilot.press("s")
            await pilot.pause()
            assert isinstance(app.screen, SettingsModal)
            app.screen.query_one("#in-work").value = "1h15m"  # type: ignore[attr-defined]
            app.screen.query_one("#in-goal").value = "5h"  # type: ignore[attr-defined]
            await pilot.click("#settings-save")
            await pilot.pause()
            assert app.settings.work_minutes == 75
            assert app.settings.daily_goal_minutes == 300

            # Manual log modal: log 45m today
            await pilot.press("a")
            await pilot.pause()
            assert isinstance(app.screen, ManualLogModal)
            app.screen.query_one("#ml-dur").value = "45m"  # type: ignore[attr-defined]
            await pilot.click("#ml-save")
            await pilot.pause()
            streaks = app.store.get_streaks()
            assert streaks.today_minutes == 45
            assert streaks.today_sessions == 1

            # Open & close Study Rhythm, Zen, Theme, Subject, Help modals cleanly
            await pilot.press("r")
            await pilot.pause()
            assert isinstance(app.screen, RhythmScreen)
            await pilot.press("escape")
            await pilot.pause()

            await pilot.press("z")
            await pilot.pause()
            assert isinstance(app.screen, ZenScreen)
            await pilot.press("escape")
            await pilot.pause()

            await pilot.press("t")
            await pilot.pause()
            assert isinstance(app.screen, ThemeModal)
            await pilot.click("#th-luna")
            await pilot.click("#th-apply")
            await pilot.pause()
            assert app.settings.theme == "luna"

            await pilot.press("n")
            await pilot.pause()
            assert isinstance(app.screen, SubjectModal)
            await pilot.press("escape")
            await pilot.pause()

            await pilot.press("question_mark")
            await pilot.pause()
            assert isinstance(app.screen, HelpModal)
            await pilot.press("escape")
            await pilot.pause()

    asyncio.run(run())


def _setup_temp_git_repo(tmp_path: Path) -> tuple[Path, Path, Path]:
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True)
    work = tmp_path / "repo"
    subprocess.run(["git", "clone", str(remote), str(work)], check=True, capture_output=True)
    for args in [
        ("config", "user.name", "Test User"),
        ("config", "user.email", "test@example.com"),
        ("checkout", "-b", "main"),
    ]:
        subprocess.run(["git", "-C", str(work), *args], check=True, capture_output=True)

    db_path = work / "data" / "bentotui.db"
    store = SQLiteStore(db_path)
    store.close()
    subprocess.run(["git", "-C", str(work), "add", "data/bentotui.db"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(work), "commit", "-m", "Init DB"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(work), "push", "-u", "origin", "main"], check=True, capture_output=True)
    return remote, work, db_path


def test_quit_prompts_and_pushes_when_sqlite_changes(tmp_path: Path):
    remote, _, db_path = _setup_temp_git_repo(tmp_path)

    async def run() -> None:
        # 1. Clean repo exits immediately without prompt
        clean_app = BentoTuiApp(db_path=db_path)
        async with clean_app.run_test(size=(128, 40)) as pilot:
            await pilot.pause()
            await pilot.press("q")
            await pilot.pause()
            assert not clean_app.is_running

        # 2. Modified DB prompts SyncExitModal on quit; cancel stays open, skip exits without push
        skip_app = BentoTuiApp(db_path=db_path)
        async with skip_app.run_test(size=(128, 40)) as pilot:
            await pilot.pause()
            await pilot.press("a")
            await pilot.pause()
            pilot.app.screen.query_one("#ml-dur").value = "30m"  # type: ignore[attr-defined]
            await pilot.click("#ml-save")
            await pilot.pause()

            await pilot.press("q")
            await pilot.pause()
            assert isinstance(skip_app.screen, SyncExitModal)

            await pilot.press("escape")
            await pilot.pause()
            assert skip_app.is_running
            assert not isinstance(skip_app.screen, SyncExitModal)

            await pilot.press("q")
            await pilot.pause()
            assert isinstance(skip_app.screen, SyncExitModal)
            await pilot.click("#sync-skip-btn")
            await pilot.pause()
            assert not skip_app.is_running
            assert inspect_db_sync_status(db_path).needs_sync

        # 3. Push failure shows error in SyncExitModal without closing; retry succeeds and exits
        subprocess.run(
            ["git", "-C", str(db_path.parent.parent), "remote", "set-url", "origin", str(tmp_path / "missing.git")],
            check=True,
            capture_output=True,
        )
        push_app = BentoTuiApp(db_path=db_path)
        async with push_app.run_test(size=(128, 40)) as pilot:
            await pilot.pause()
            await pilot.press("q")
            await pilot.pause()
            assert isinstance(push_app.screen, SyncExitModal)
            await pilot.click("#sync-push-btn")
            await pilot.pause()
            assert push_app.is_running
            assert isinstance(push_app.screen, SyncExitModal)
            err_text = str(push_app.screen.query_one("#sync-error").render())
            assert "Failed to push" in err_text

            subprocess.run(
                ["git", "-C", str(db_path.parent.parent), "remote", "set-url", "origin", str(remote)],
                check=True,
                capture_output=True,
            )
            await pilot.click("#sync-push-btn")
            await pilot.pause()
            assert not push_app.is_running

    asyncio.run(run())

    assert not inspect_db_sync_status(db_path).needs_sync
    log = subprocess.run(
        ["git", "-C", str(remote), "log", "--oneline", "main"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "Sync heatmap data" in log

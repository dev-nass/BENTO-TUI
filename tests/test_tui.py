"""End-to-end Textual Pilot integration tests for Bentotui."""

from __future__ import annotations

import asyncio
from datetime import date

from bentotui.app import BentoTuiApp
from bentotui.screens.modals import HelpModal, ManualLogModal, SubjectModal, ThemeModal
from bentotui.screens.rhythm_screen import RhythmScreen
from bentotui.screens.settings_screen import SettingsModal
from bentotui.screens.zen_screen import ZenScreen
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

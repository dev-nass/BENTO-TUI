"""Command-line entry point for Bentotui."""

from __future__ import annotations

import argparse
from pathlib import Path

from bentotui.app import BentoTuiApp
from bentotui.themes import THEME_ORDER


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bentotui",
        description="Bentodoro-inspired Pomodoro timer TUI with customizable study/break hours and activity heatmap.",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Launch with an isolated 220-day sample study dataset to preview the heatmap.",
    )
    parser.add_argument(
        "--ascii",
        action="store_true",
        help="Use geometric Unicode fallback symbols instead of Nerd Font glyphs.",
    )
    parser.add_argument(
        "--theme",
        choices=THEME_ORDER,
        default=None,
        help="Start with a specific color theme.",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="Custom SQLite database path (defaults to ~/.local/share/bentodoro-tui/bentotui.db).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    app = BentoTuiApp(
        db_path=args.db,
        demo=args.demo,
        ascii_icons=args.ascii,
        initial_theme=args.theme,
    )
    app.run()
    return 0

![Bentotui — Terminal Pomodoro & Activity Heatmap](assets/banner.jpg)

# Bentotui

A Bentodoro-inspired Pomodoro timer TUI with customizable study hours, break durations, Reverse flow mode, Subject tracking, and an interactive local Activity Heatmap.

## Quick Start

```bash
# Run with your local SQLite history (~/.local/share/bentodoro-tui/bentotui.db)
./bentotui

# Preview with an isolated 220-day sample study dataset (does not touch your DB)
./bentotui --demo

# Start in a specific theme (obsidian | alabaster | bloom | luna | moss)
./bentotui --theme luna

# Use geometric Unicode symbols instead of Nerd Font glyphs
./bentotui --ascii
```

## Key Features

- **Classic & Reverse Pomodoro Modes (`v`)**:
  - **Classic**: Customizable Study, Short Break, and Long Break cycles with Auto-start (`Auto`) and quick presets (`1` `25/5`, `2` `50/10`, `3` `90/20`, `4` `2h/30`).
  - **Reverse (Flow Mode)**: Counts up from `00:00` toward a configurable cap and unlocks tiered break minutes as you sustain focus.
- **Flexible Study Hours & Goals (`s`)**: Enter durations as minutes (`90m`), hours (`2h`, `1h30m`), or `HH:MM` (`1:30`), plus a Daily Study Goal bar.
- **Interactive Local Activity Heatmap**:
  - Responsive 7×N GitHub-style matrix (`18w` / `26w` / `52w`) scaled dynamically to your Daily Study Goal.
  - Navigate cells with `h/j/k/l`, arrow keys, or mouse click to inspect that day's study hours, breaks, sessions, and subjects.
  - Filter the heatmap by Subject (`f`) or backfill offline sessions manually (`a`).
- **Your Study Rhythm (`r`)**: 7-day trend, weekday averages, 24-hour time-of-day distribution, subject totals, and session history management.
- **Zen Fullscreen Timer (`z`)** & **5 Calibrated Themes (`t`)**: `Obsidian Ember`, `Alabaster Ember`, `Bloom Dusk`, `Luna Violet`, and `Moss Forest`.

## Development & Tests

```bash
.venv/bin/pytest -v tests
```

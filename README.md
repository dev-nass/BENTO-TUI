![Bentotui — Terminal Pomodoro & Activity Heatmap](assets/banner.jpg)

# Bentotui

A Bentodoro-inspired Pomodoro timer TUI with customizable study hours, break durations, Reverse flow mode, Subject tracking, and an interactive Activity Heatmap synced via your GitHub fork.

## Installation (Fork — Do Not Download Directly)

> **Important:** **Fork this repository** on GitHub and clone your fork instead of downloading a ZIP or downloading the repo directly.
>
> Bentotui stores your study sessions, subjects, settings, and Activity Heatmap inside the repository at `data/bentotui.db`. Downloading the files directly strips Git history and remote tracking, so Bentotui won't be able to sync and push your heatmap data to GitHub. Using your own fork (recommended: set it to private if you want your study logs private) lets Bentotui commit and push `data/bentotui.db` directly to your GitHub repository.

```bash
# 1. Fork the repository on GitHub, then clone YOUR fork
git clone https://github.com/<your-username>/BENTO-TUI.git
cd BENTO-TUI

# 2. Set up the Python environment
python3 -m venv .venv
.venv/bin/pip install -e .

# 3. Optional: remove any existing database if you want to start with an empty heatmap
rm -f data/bentotui.db
```

Make sure Git can push from your terminal without interactive prompts (e.g., via SSH keys, `gh auth login`, or a Git credential helper). If you switch machines, run `git pull` before launching Bentotui.

## Quick Start

```bash
# Run with your repository SQLite database (data/bentotui.db)
./bentotui

# Preview with an isolated 220-day sample study dataset (does not touch data/bentotui.db)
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
- **Interactive GitHub-Synced Activity Heatmap**:
  - Responsive 7×N GitHub-style matrix (`18w` / `26w` / `52w`) scaled dynamically to your Daily Study Goal, backed by `data/bentotui.db`.
  - Navigate cells with `h/j/k/l`, arrow keys, or mouse click to inspect that day's study hours, breaks, sessions, and subjects.
  - Filter the heatmap by Subject (`f`) or backfill offline sessions manually (`a`).
  - **Sync-on-Exit (`q`)**: Detects uncommitted or unpushed changes in `data/bentotui.db` and prompts you to commit and push them to your GitHub fork before exiting.
- **Your Study Rhythm (`r`)**: 7-day trend, weekday averages, 24-hour time-of-day distribution, subject totals, and session history management.
- **Zen Fullscreen Timer (`z`)** & **5 Calibrated Themes (`t`)**: `Obsidian Ember`, `Alabaster Ember`, `Bloom Dusk`, `Luna Violet`, and `Moss Forest`.

## Development & Tests

```bash
.venv/bin/pytest -v tests
```

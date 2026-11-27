"""Single-cell Nerd Font and ASCII fallback icon sets."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class IconSet:
    """Strictly 1-cell-wide icons so Rich/Textual layouts never shift."""

    timer: str
    flame: str
    calendar: str
    book: str
    gear: str
    play: str
    pause: str
    stop: str
    reset: str
    chart: str
    volume_on: str
    volume_off: str
    bell: str
    palette: str
    plus: str
    check: str
    bolt: str
    expand: str
    tag: str
    dot: str
    diamond: str
    block_filled: str
    block_cursor: str
    arrow_right: str


NERD_ICONS = IconSet(
    timer="\uf017",
    flame="\uf490",
    calendar="\uf073",
    book="\uf02d",
    gear="\uf013",
    play="\uf04b",
    pause="\uf04c",
    stop="\uf04d",
    reset="\uf01e",
    chart="\uf080",
    volume_on="\uf028",
    volume_off="\uf026",
    bell="\uf0f3",
    palette="\uf1fc",
    plus="\uf055",
    check="\uf00c",
    bolt="\uf0e7",
    expand="\uf065",
    tag="\uf02b",
    dot="●",
    diamond="◆",
    block_filled="■",
    block_cursor="▣",
    arrow_right="▸",
)

ASCII_ICONS = IconSet(
    timer="◷",
    flame="✦",
    calendar="▦",
    book="▤",
    gear="⚙",
    play="▶",
    pause="❚",
    stop="■",
    reset="↺",
    chart="▥",
    volume_on="♪",
    volume_off="×",
    bell="◈",
    palette="◐",
    plus="+",
    check="✓",
    bolt="⚡",
    expand="⤢",
    tag="◆",
    dot="●",
    diamond="◆",
    block_filled="■",
    block_cursor="▣",
    arrow_right="▸",
)

_ACTIVE_ICONS: IconSet = NERD_ICONS


def set_ascii_mode(enabled: bool) -> None:
    """Switch globally between JetBrainsMono Nerd Font glyphs and geometric fallback."""
    global _ACTIVE_ICONS
    _ACTIVE_ICONS = ASCII_ICONS if enabled else NERD_ICONS


def get_icons() -> IconSet:
    """Return the active IconSet."""
    return _ACTIVE_ICONS

"""Precision Unicode half-block big-digit clock and fractional progress bars."""

from __future__ import annotations

from rich.text import Text

# 5-row tall, 6-column wide geometric rounded block font using █ ▀ ▄
_DIGITS: dict[str, tuple[str, ...]] = {
    "0": (
        "▄████▄",
        "██  ██",
        "██  ██",
        "██  ██",
        "▀████▀",
    ),
    "1": (
        "  ▄██ ",
        "   ██ ",
        "   ██ ",
        "   ██ ",
        " █████",
    ),
    "2": (
        "▄████▄",
        "    ██",
        "▄████▀",
        "██    ",
        "██████",
    ),
    "3": (
        "▄████▄",
        "    ██",
        " ▀███▄",
        "    ██",
        "▀████▀",
    ),
    "4": (
        "██  ██",
        "██  ██",
        "▀█████",
        "    ██",
        "    ██",
    ),
    "5": (
        "██████",
        "██    ",
        "▀████▄",
        "    ██",
        "▀████▀",
    ),
    "6": (
        "▄████▄",
        "██    ",
        "█████▄",
        "██  ██",
        "▀████▀",
    ),
    "7": (
        "██████",
        "    ██",
        "   ██ ",
        "  ██  ",
        "  ██  ",
    ),
    "8": (
        "▄████▄",
        "██  ██",
        "▄████▄",
        "██  ██",
        "▀████▀",
    ),
    "9": (
        "▄████▄",
        "██  ██",
        "▀█████",
        "    ██",
        "▄████▀",
    ),
    ":": (
        "  ",
        "██",
        "  ",
        "██",
        "  ",
    ),
}

# Compact 3-row fallback for very short terminal heights
_DIGITS_COMPACT: dict[str, tuple[str, ...]] = {
    "0": ("▄███▄", "█   █", "▀███▀"),
    "1": (" ▄█  ", "  █  ", "▄███▄"),
    "2": ("▀███▄", " ▄█▀ ", "█████"),
    "3": ("▀███▄", " ▀██▄", "▄███▀"),
    "4": ("█   █", "▀████", "    █"),
    "5": ("█████", "█▄▄▄ ", "▄▄▄█▀"),
    "6": ("▄███▄", "█▄▄▄ ", "▀███▀"),
    "7": ("█████", "   █ ", "  █  "),
    "8": ("▄███▄", "▄███▄", "▀███▀"),
    "9": ("▄███▄", "▀████", "▄███▀"),
    ":": (" ", "▪", "▪"),
}

_SUBCELL_BLOCKS = " ▏▎▍▌▋▊▉█"


def render_big_clock(
    time_str: str,
    *,
    digit_color: str,
    colon_color: str,
    compact: bool = False,
) -> Text:
    """Render a clock string such as '25:00' or '1:30:00' as crisp block art."""
    glyphs = _DIGITS_COMPACT if compact else _DIGITS
    rows = 3 if compact else 5
    gap = "  "

    lines: list[Text] = []
    for row_idx in range(rows):
        line = Text()
        for idx, ch in enumerate(time_str):
            pattern = glyphs.get(ch, glyphs["0"])
            if idx > 0:
                line.append(gap)
            color = colon_color if ch == ":" else digit_color
            style = f"bold {color}"
            # Split spaces from solid blocks so SVG renderers & terminals align columns identically
            run = ""
            run_is_space: bool | None = None
            for cell in pattern[row_idx]:
                is_space = cell == " "
                if run_is_space is None or is_space == run_is_space:
                    run += cell
                    run_is_space = is_space
                else:
                    line.append(run, style="" if run_is_space else style)
                    run = cell
                    run_is_space = is_space
            if run:
                line.append(run, style="" if run_is_space else style)
        lines.append(line)

    out = Text()
    for i, line in enumerate(lines):
        if i > 0:
            out.append("\n")
        out.append_text(line)
    return out


def render_fractional_bar(
    fraction: float,
    width: int,
    *,
    fill_color: str,
    track_color: str,
) -> Text:
    """Render an 8x sub-cell precision horizontal progress bar."""
    safe_width = max(4, width)
    clamped = max(0.0, min(1.0, fraction))
    total_eighths = round(clamped * safe_width * 8)
    full_cells, remainder = divmod(total_eighths, 8)

    bar = Text()
    if full_cells > 0:
        bar.append("█" * full_cells, style=fill_color)
    remaining_cells = safe_width - full_cells
    if remaining_cells > 0 and remainder > 0:
        bar.append(_SUBCELL_BLOCKS[remainder], style=f"{fill_color} on {track_color}")
        remaining_cells -= 1
    if remaining_cells > 0:
        bar.append("█" * remaining_cells, style=track_color)
    return bar

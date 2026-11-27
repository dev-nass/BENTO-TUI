"""Bentodoro-inspired calibrated color palettes and Textual Theme definitions."""

from __future__ import annotations

from dataclasses import dataclass
from textual.theme import Theme


@dataclass(frozen=True, slots=True)
class ThemePalette:
    """Full color spec shared by Textual CSS and custom Rich canvas widgets."""

    key: str
    label: str
    description: str
    dark: bool
    background: str
    surface: str
    panel: str
    boost: str
    border: str
    border_muted: str
    foreground: str
    text_secondary: str
    text_muted: str
    primary: str          # Focus / active state / high heatmap
    secondary: str        # Warm highlight / amber
    success: str          # Break / goal completed
    warning: str
    error: str
    heatmap_levels: tuple[str, str, str, str, str]
    subject_swatches: tuple[str, ...]

    def to_textual_theme(self) -> Theme:
        """Convert palette into a Textual Theme with CSS variables."""
        return Theme(
            name=self.key,
            dark=self.dark,
            background=self.background,
            surface=self.surface,
            panel=self.panel,
            boost=self.boost,
            foreground=self.foreground,
            primary=self.primary,
            secondary=self.secondary,
            success=self.success,
            warning=self.warning,
            error=self.error,
            accent=self.primary,
            variables={
                "card-border": self.border,
                "card-border-muted": self.border_muted,
                "text-secondary": self.text_secondary,
                "text-muted": self.text_muted,
                "focus-accent": self.primary,
                "break-accent": self.success,
                "pill-bg": self.panel,
                "bar-track": self.heatmap_levels[0],
            },
        )


THEMES: dict[str, ThemePalette] = {
    "obsidian": ThemePalette(
        key="obsidian",
        label="Obsidian Ember",
        description="Bentodoro Dark — charcoal obsidian cards & ember orange",
        dark=True,
        background="#090A0F",
        surface="#12141C",
        panel="#1A1D28",
        boost="#222636",
        border="#272C3C",
        border_muted="#1C202C",
        foreground="#F3F4F6",
        text_secondary="#9CA3AF",
        text_muted="#5C6478",
        primary="#FF6B35",
        secondary="#F59E0B",
        success="#10B981",
        warning="#F59E0B",
        error="#EF4444",
        heatmap_levels=("#1B1F2C", "#4C2519", "#8B391E", "#CA5127", "#FF6B35"),
        subject_swatches=("#FF6B35", "#38BDF8", "#10B981", "#A78BFA", "#F59E0B", "#FB7185"),
    ),
    "alabaster": ThemePalette(
        key="alabaster",
        label="Alabaster Ember",
        description="Bentodoro Light — warm paper canvas & crisp white bento cards",
        dark=False,
        background="#F3F0EA",
        surface="#FFFFFF",
        panel="#EAE6DD",
        boost="#DFD9CE",
        border="#D6D0C4",
        border_muted="#E5E0D5",
        foreground="#18181B",
        text_secondary="#52525B",
        text_muted="#8A8891",
        primary="#E85925",
        secondary="#D97706",
        success="#059669",
        warning="#D97706",
        error="#DC2626",
        heatmap_levels=("#E5E0D5", "#FCD9C4", "#F9AE81", "#F28047", "#E85925"),
        subject_swatches=("#E85925", "#0284C7", "#059669", "#7C3AED", "#D97706", "#E11D48"),
    ),
    "bloom": ThemePalette(
        key="bloom",
        label="Bloom Dusk",
        description="Warm plum charcoal with soft rose-coral accents",
        dark=True,
        background="#120E14",
        surface="#1B151E",
        panel="#261D2A",
        boost="#322638",
        border="#3A2C40",
        border_muted="#291F2E",
        foreground="#FAF5F8",
        text_secondary="#C5B3C9",
        text_muted="#7E6B84",
        primary="#FB7185",
        secondary="#F472B6",
        success="#34D399",
        warning="#FBBF24",
        error="#F43F5E",
        heatmap_levels=("#261D2A", "#4F2032", "#87324F", "#C24A6F", "#FB7185"),
        subject_swatches=("#FB7185", "#F472B6", "#34D399", "#C084FC", "#FBBF24", "#38BDF8"),
    ),
    "luna": ThemePalette(
        key="luna",
        label="Luna Violet",
        description="Midnight indigo surfaces with luminous amethyst accents",
        dark=True,
        background="#0B0A14",
        surface="#131122",
        panel="#1C1932",
        boost="#262242",
        border="#2E294E",
        border_muted="#1F1B36",
        foreground="#F1EFFF",
        text_secondary="#A6A1CB",
        text_muted="#66608F",
        primary="#A78BFA",
        secondary="#C084FC",
        success="#34D399",
        warning="#FBBF24",
        error="#FB7185",
        heatmap_levels=("#1C1932", "#32255E", "#523A94", "#7B5BC8", "#A78BFA"),
        subject_swatches=("#A78BFA", "#38BDF8", "#34D399", "#F472B6", "#FBBF24", "#FB7185"),
    ),
    "moss": ThemePalette(
        key="moss",
        label="Moss Forest",
        description="Deep forest slate with vibrant sage-emerald accents",
        dark=True,
        background="#09100D",
        surface="#101A15",
        panel="#17251E",
        boost="#203329",
        border="#263A30",
        border_muted="#1A2821",
        foreground="#ECFDF5",
        text_secondary="#95B5A3",
        text_muted="#557262",
        primary="#4ADE80",
        secondary="#A3E635",
        success="#FBBF24",
        warning="#F59E0B",
        error="#FB7185",
        heatmap_levels=("#17251E", "#19432B", "#226B41", "#319F5D", "#4ADE80"),
        subject_swatches=("#4ADE80", "#FBBF24", "#38BDF8", "#A3E635", "#FB7185", "#C084FC"),
    ),
}

THEME_ORDER = ["obsidian", "alabaster", "bloom", "luna", "moss"]


def get_palette(theme_key: str) -> ThemePalette:
    """Return palette for key, falling back to obsidian."""
    return THEMES.get(theme_key, THEMES["obsidian"])

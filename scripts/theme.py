"""Shared colours and fonts for every image on the profile.

The palette mirrors the portfolio site (ronitshetty.github.io): graphite
backgrounds, warm ink and a single gold accent. Each image is rendered in a
dark and a light variant so the README can pick one with <picture> and
prefers-color-scheme.
"""

from __future__ import annotations

from dataclasses import dataclass

FONT_SANS = (
    "'Space Grotesk','Segoe UI',Inter,system-ui,-apple-system,"
    "Helvetica,Arial,sans-serif"
)
FONT_MONO = (
    "'JetBrains Mono',ui-monospace,SFMono-Regular,Menlo,Consolas,"
    "'Liberation Mono',monospace"
)

# Average advance width of one monospace glyph, as a fraction of the font size.
# Menlo and DejaVu Sans Mono are 0.602, Consolas 0.55; the upper value keeps
# boxes from clipping text on any of them.
MONO_ADVANCE = 0.61


@dataclass(frozen=True)
class Theme:
    name: str
    bg: str
    panel: str
    line: str
    line_opacity: float
    ink: str
    muted: str
    dim: str
    gold: str
    # A quiet neutral for "everything else" in charts.
    neutral: str
    # Five shades from "no activity" to "most activity", used by bars and graphs.
    ramp: tuple[str, str, str, str, str]


DARK = Theme(
    name="dark",
    bg="#08090b",
    panel="#101114",
    line="#ffffff",
    line_opacity=0.08,
    ink="#f2efe8",
    muted="#a7a49c",
    dim="#73716b",
    gold="#D4AF37",
    neutral="#3a3c42",
    ramp=("#16181c", "#4a3d14", "#7a6420", "#a8892a", "#D4AF37"),
)

# On a light background the portfolio gold is too faint for text (about 2:1),
# so the light theme uses a deeper gold that clears WCAG AA (4.5:1) on #f7f5ef.
LIGHT = Theme(
    name="light",
    bg="#f7f5ef",
    panel="#ffffff",
    line="#000000",
    line_opacity=0.10,
    ink="#16181c",
    muted="#4f4d48",
    dim="#66645e",
    gold="#7f640f",
    neutral="#c9c6bd",
    ramp=("#ebe8e0", "#ead9a0", "#d6b95a", "#b08f2a", "#7f640f"),
)

THEMES = (DARK, LIGHT)

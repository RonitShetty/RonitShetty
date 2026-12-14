"""Render the hand-made profile images (header and skills) into assets/.

These images change only when this file changes, so they are committed to the
repository. CI re-renders them and fails if the committed files are stale.

Usage:
    python3 scripts/render_static_assets.py            # write assets/
    python3 scripts/render_static_assets.py --check    # exit 1 if assets/ is stale
"""

from __future__ import annotations

import argparse
import sys
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from svgkit import write_if_changed  # noqa: E402
from theme import FONT_MONO, FONT_SANS, MONO_ADVANCE, THEMES, Theme  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

NAME = "Ronit Shetty"
ROLE = "AI Engineer"
TAGLINE = "LLM security · reinforcement learning · data engineering"
STATUS = "Open to AI engineering roles"
BOOT_LINES = (
    ("$", "boot ronit.shetty"),
    ("[ ok ]", "loading models"),
    ("[ ok ]", "mounting guardrails"),
    ("[ ok ]", "streaming lakehouse pipelines"),
)

SKILLS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "AI & ML",
        (
            "PyTorch",
            "TensorFlow",
            "LLMs (BERT, GPT)",
            "LangChain",
            "NLP",
            "OpenCV",
            "Reinforcement Learning",
        ),
    ),
    (
        "Data",
        (
            "Databricks",
            "PySpark",
            "Snowflake",
            "Apache Hive",
            "Hadoop",
            "Power BI",
            "Tableau",
        ),
    ),
    (
        "Backend & Cloud",
        (
            "FastAPI",
            "Spring Boot",
            "REST APIs",
            "Docker",
            "Kubernetes",
            "AWS",
            "Google Cloud",
        ),
    ),
    (
        "Languages & Tools",
        (
            "Python",
            "Java",
            "SQL",
            "JavaScript",
            "HiveQL",
            "React Native",
            "UiPath",
            "Git",
            "Linux",
        ),
    ),
)


def _mono_width(text: str, size: float) -> float:
    return len(text) * size * MONO_ADVANCE


def render_header(t: Theme) -> str:
    width, height = 1000, 300
    mono = 15
    line_h = 30
    px, py, pw, ph = 36, 40, 460, 220  # terminal panel
    text_x = px + 24
    first_base = py + 66

    # Timing (seconds). Everything ends in its final, readable state, and the
    # reduced-motion rule simply removes the animations.
    start, per_line = 0.35, 0.55
    reveal_at = start + per_line * len(BOOT_LINES) + 0.35

    style = f"""
    .mono {{ font-family: {FONT_MONO}; }}
    .sans {{ font-family: {FONT_SANS}; }}
    .cursor {{ animation: blink 1.05s steps(2, start) {reveal_at:.2f}s infinite; }}
    @keyframes blink {{ to {{ visibility: hidden; }} }}
    .rise {{ animation: rise .7s ease-out var(--t) both; }}
    @keyframes rise {{ from {{ opacity: 0; transform: translateY(10px); }} to {{ opacity: 1; transform: none; }} }}
    .grow {{ transform-box: fill-box; transform-origin: left center; animation: grow .9s ease-out var(--t) both; }}
    @keyframes grow {{ from {{ transform: scaleX(0); }} to {{ transform: scaleX(1); }} }}
    .pulse {{ animation: pulse 2.4s ease-in-out {reveal_at + 0.8:.2f}s infinite; }}
    @keyframes pulse {{ 50% {{ opacity: .35; }} }}
    @media (prefers-reduced-motion: reduce) {{
      .cover, .cursor, .rise, .grow, .pulse {{ animation: none !important; }}
    }}
    """

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
        f"<title id=\"title\">{escape(NAME)}, {escape(ROLE)}</title>",
        "<desc id=\"desc\">A terminal boots with the lines "
        + ", ".join(escape(text) for _, text in BOOT_LINES[1:])
        + f", then the name {escape(NAME)} appears with the role {escape(ROLE)}.</desc>",
        "<!--STYLE-->",
        "<defs>",
        f'<pattern id="grid" width="28" height="28" patternUnits="userSpaceOnUse">'
        f'<path d="M28 0H0V28" fill="none" stroke="{t.line}" stroke-opacity="{t.line_opacity * 0.6:.3f}"/>'
        "</pattern>",
        # Inset by 2px so the sliding covers never paint over the panel border.
        f'<clipPath id="panel"><rect x="{px + 2}" y="{py + 2}" width="{pw - 4}" height="{ph - 4}" rx="10"/></clipPath>',
        "</defs>",
        f'<rect width="{width}" height="{height}" rx="16" fill="{t.bg}"/>',
        f'<rect width="{width}" height="{height}" rx="16" fill="url(#grid)"/>',
        # Terminal panel
        f'<rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="12" fill="{t.panel}" '
        f'stroke="{t.line}" stroke-opacity="{t.line_opacity * 2:.2f}"/>',
    ]
    for i, colour in enumerate((t.dim, t.dim, t.gold)):
        parts.append(f'<circle cx="{px + 22 + i * 16}" cy="{py + 20}" r="4.5" fill="{colour}" fill-opacity=".8"/>')
    parts.append(
        f'<text x="{px + pw - 20}" y="{py + 24}" text-anchor="end" class="mono" font-size="12" '
        f'fill="{t.dim}">~/ronit</text>'
    )

    covers: list[str] = []
    type_rules: list[str] = []
    for i, (prefix, text) in enumerate(BOOT_LINES):
        y = first_base + i * line_h
        full = f"{prefix} {text}"
        parts.append(
            f'<text x="{text_x}" y="{y}" class="mono" font-size="{mono}" xml:space="preserve">'
            f'<tspan fill="{t.gold}">{escape(prefix)}</tspan>'
            f'<tspan fill="{t.ink if i else t.muted}"> {escape(text)}</tspan></text>'
        )
        w = round(_mono_width(full, mono) + 10)
        # The cover rect hides the line and slides off it one character at a
        # time. Its resting position (the transform attribute) is already off
        # the text, so any renderer without CSS animation, or a visitor who
        # prefers reduced motion, sees the finished line.
        covers.append(
            f'<rect class="cover c{i}" x="{text_x - 2}" y="{y - mono - 3}" width="{w}" height="{mono + 10}" '
            f'fill="{t.panel}" transform="translate({w} 0)"/>'
        )
        type_rules.append(
            f".c{i} {{ animation: type{i} {per_line - 0.1:.2f}s steps({len(full)}, end) "
            f"{start + i * per_line:.2f}s both; }} "
            f"@keyframes type{i} {{ from {{ transform: translateX(0); }} to {{ transform: translateX({w}px); }} }}"
        )
    ready_y = first_base + len(BOOT_LINES) * line_h
    parts.append(
        f'<text x="{text_x}" y="{ready_y}" class="mono rise" font-size="{mono}" fill="{t.muted}" '
        f'style="--t:{reveal_at - 0.3:.2f}s">ready</text>'
    )
    parts.append(
        f'<rect class="cursor" x="{text_x + _mono_width("ready ", mono):.0f}" y="{ready_y - mono + 2}" '
        f'width="{mono * 0.6:.0f}" height="{mono + 2}" fill="{t.gold}"/>'
    )
    parts.append(f'<g clip-path="url(#panel)">{"".join(covers)}</g>')

    # Right column: name, role, tagline, status chip, framed by corner brackets.
    rx0, ry0, rx1, ry1 = 528, 58, 966, 262
    b = 18
    bracket = (
        f"M{rx0} {ry0 + b}V{ry0}H{rx0 + b} M{rx1 - b} {ry0}H{rx1}V{ry0 + b} "
        f"M{rx1} {ry1 - b}V{ry1}H{rx1 - b} M{rx0 + b} {ry1}H{rx0}V{ry1 - b}"
    )
    nx = 556
    chip_text_w = _mono_width(STATUS, 12)
    chip_w = chip_text_w + 44
    parts += [
        f'<path d="{bracket}" fill="none" stroke="{t.gold}" stroke-width="2" stroke-linecap="round" '
        f'class="rise" style="--t:{reveal_at - 0.2:.2f}s"/>',
        f'<g class="rise" style="--t:{reveal_at:.2f}s">',
        f'<text x="{nx}" y="128" class="sans" font-size="52" font-weight="700" fill="{t.ink}">'
        f'{escape(NAME)}<tspan fill="{t.gold}">.</tspan></text>',
        "</g>",
        f'<rect class="grow" x="{nx + 2}" y="146" width="120" height="3" rx="1.5" fill="{t.gold}" '
        f'style="--t:{reveal_at + 0.25:.2f}s"/>',
        f'<g class="rise" style="--t:{reveal_at + 0.3:.2f}s">',
        f'<text x="{nx}" y="182" class="mono" font-size="20" font-weight="500" fill="{t.gold}">{escape(ROLE)}</text>',
        f'<text x="{nx}" y="212" class="sans" font-size="15" fill="{t.muted}">{escape(TAGLINE)}</text>',
        f'<rect x="{nx}" y="228" width="{chip_w:.0f}" height="26" rx="13" fill="{t.panel}" '
        f'stroke="{t.gold}" stroke-opacity=".45"/>',
        f'<circle class="pulse" cx="{nx + 16}" cy="241" r="4" fill="{t.gold}"/>',
        f'<text x="{nx + 30}" y="245.5" class="mono" font-size="12" fill="{t.ink}">{escape(STATUS)}</text>',
        "</g>",
        "</svg>",
    ]
    css = " ".join((style + " ".join(type_rules)).split())
    return "\n".join(parts).replace("<!--STYLE-->", f"<style>{css}</style>", 1) + "\n"


def render_skills(t: Theme) -> str:
    width = 1000
    pad_x, label_w = 28, 176
    chip_font, chip_h, chip_gap, chip_pad = 13, 30, 8, 13
    row_gap = 12
    x_start, x_max = pad_x + label_w, width - pad_x

    rows: list[str] = []
    y = 28
    for label, items in SKILLS:
        x = x_start
        rows.append(
            f'<text x="{pad_x}" y="{y + chip_h / 2 + 4:.1f}" class="mono" font-size="12" '
            f'letter-spacing=".08em" fill="{t.gold}">{escape(label.upper())}</text>'
        )
        for item in items:
            w = _mono_width(item, chip_font) + chip_pad * 2
            if x + w > x_max:
                x = x_start
                y += chip_h + chip_gap
            rows.append(
                f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{chip_h}" rx="7" fill="{t.panel}" '
                f'stroke="{t.line}" stroke-opacity="{t.line_opacity * 2:.2f}"/>'
                f'<text x="{x + w / 2:.1f}" y="{y + chip_h / 2 + 4.5:.1f}" text-anchor="middle" '
                f'class="mono" font-size="{chip_font}" fill="{t.ink}">{escape(item)}</text>'
            )
            x += w + chip_gap
        y += chip_h + row_gap + 10
    height = y - 10 + 18

    all_items = "; ".join(f"{label}: {', '.join(items)}" for label, items in SKILLS)
    return (
        "\n".join(
            [
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
                f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
                "<title id=\"title\">Skills</title>",
                f"<desc id=\"desc\">{escape(all_items)}</desc>",
                f"<style>.mono {{ font-family: {FONT_MONO}; }}</style>",
                f'<rect width="{width}" height="{height}" rx="16" fill="{t.bg}"/>',
                *rows,
                "</svg>",
            ]
        )
        + "\n"
    )


def build() -> dict[Path, str]:
    files: dict[Path, str] = {}
    for theme in THEMES:
        files[ASSETS / f"header-{theme.name}.svg"] = render_header(theme)
        files[ASSETS / f"skills-{theme.name}.svg"] = render_skills(theme)
    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if assets/ is out of date")
    args = parser.parse_args(argv)

    stale = []
    for path, content in build().items():
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                stale.append(path.relative_to(ROOT))
        else:
            write_if_changed(path, content)
    if stale:
        print("Out of date, run scripts/render_static_assets.py:", *stale, sep="\n  ", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

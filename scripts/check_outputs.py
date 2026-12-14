"""Check every generated image before it is published to the output branch.

Fails if an expected file is missing, is not well-formed SVG, is suspiciously
small or large, or contains active content. GitHub never runs scripts in
README images, but a malformed or empty file would still show as broken, so
it is better to keep yesterday's images than to publish a bad one.

Usage: python3 scripts/check_outputs.py DIR
"""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

EXPECTED = (
    "activity-dark.svg",
    "activity-light.svg",
    "languages-dark.svg",
    "languages-light.svg",
    "snake-dark.svg",
    "snake-light.svg",
    "contrib-3d-dark.svg",
    "contrib-3d-light.svg",
)
MIN_BYTES = 500
MAX_BYTES = 5 * 1024 * 1024
BANNED_TAGS = {"script", "foreignObject", "iframe", "object", "embed"}
SVG_NS = "{http://www.w3.org/2000/svg}"


def check_file(path: Path) -> list[str]:
    problems: list[str] = []
    size = path.stat().st_size
    if not MIN_BYTES <= size <= MAX_BYTES:
        problems.append(f"{path.name}: unexpected size {size} bytes")
        return problems
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as err:
        return [f"{path.name}: not well-formed XML ({err})"]
    if root.tag != f"{SVG_NS}svg":
        problems.append(f"{path.name}: root element is {root.tag}, not svg")
    for el in root.iter():
        tag = el.tag.removeprefix(SVG_NS)
        if tag in BANNED_TAGS:
            problems.append(f"{path.name}: contains <{tag}>")
        for attr, value in el.attrib.items():
            name = attr.rsplit("}", 1)[-1].lower()
            if name.startswith("on"):
                problems.append(f"{path.name}: event handler attribute {name}")
            if name == "href" and not value.startswith("#"):
                problems.append(f"{path.name}: external reference {value[:60]!r}")
    return problems


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    folder = Path(argv[1])
    problems: list[str] = []
    for name in EXPECTED:
        path = folder / name
        if not path.is_file():
            problems.append(f"{name}: missing")
            continue
        problems.extend(check_file(path))
    extra = sorted(p.name for p in folder.iterdir() if p.name not in EXPECTED)
    if extra:
        problems.append(f"unexpected files: {', '.join(extra)}")
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    if not problems:
        print(f"All {len(EXPECTED)} images look good.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

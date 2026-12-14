"""Tests for the profile generators. Run with: python3 -m unittest discover -s tests"""

from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import profile_data as gen  # noqa: E402
import render_static_assets as static  # noqa: E402
from theme import THEMES  # noqa: E402

FIXTURE = json.loads((ROOT / "tests" / "fixture.json").read_text(encoding="utf-8"))

SVG_NS = "{http://www.w3.org/2000/svg}"


def assert_safe_svg(case: unittest.TestCase, svg: str) -> ET.Element:
    root = ET.fromstring(svg)  # raises on malformed XML
    case.assertEqual(root.tag, f"{SVG_NS}svg")
    tags = {el.tag.removeprefix(SVG_NS) for el in root.iter()}
    for banned in ("script", "foreignObject", "image", "a", "iframe"):
        case.assertNotIn(banned, tags)
    for el in root.iter():
        for attr in el.attrib:
            case.assertFalse(attr.lower().startswith("on"), f"event handler {attr}")
            case.assertNotIn("href", attr.lower())
    case.assertIsNotNone(root.find(f"{SVG_NS}title"))
    case.assertIsNotNone(root.find(f"{SVG_NS}desc"))
    return root


class ParseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = gen.parse(FIXTURE)

    def test_totals(self) -> None:
        self.assertEqual(self.profile.login, "RonitShetty")
        self.assertEqual(self.profile.contributions_last_year, 227)
        self.assertEqual(self.profile.stars, 7)
        self.assertEqual(self.profile.public_repos, 8)

    def test_missing_field_is_an_error(self) -> None:
        broken = copy.deepcopy(FIXTURE)
        del broken[0]["user"]["contributionsCollection"]
        with self.assertRaises(gen.ProfileError):
            gen.parse(broken)

    def test_negative_count_is_an_error(self) -> None:
        broken = copy.deepcopy(FIXTURE)
        broken[0]["user"]["issues"]["totalCount"] = -1
        with self.assertRaises(gen.ProfileError):
            gen.parse(broken)

    def test_languages_sum_to_100(self) -> None:
        langs = gen.top_languages(self.profile)
        self.assertAlmostEqual(sum(p for _, p in langs), 100.0, places=6)
        self.assertLessEqual(len(langs), gen.TOP_LANGUAGES + 1)
        self.assertEqual(langs[-1][0], "Other")

    def test_hidden_languages(self) -> None:
        with mock.patch.dict(os.environ, {"PROFILE_HIDE_LANGUAGES": "Jupyter Notebook, html"}):
            names = [name for name, _ in gen.top_languages(self.profile)]
        self.assertNotIn("Jupyter Notebook", names)
        self.assertNotIn("HTML", names)


class RecentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = gen.parse(FIXTURE)

    def test_skips_profile_repo_and_archived(self) -> None:
        names = [r.name for r in gen.recent_repos(self.profile)]
        self.assertNotIn("RonitShetty", names)
        self.assertNotIn("old-archived", names)
        self.assertEqual(names[0], "ronitshetty.github.io")
        self.assertEqual(len(names), gen.RECENT_COUNT)

    def test_untrusted_description_is_escaped(self) -> None:
        text = gen.render_recent(self.profile)
        self.assertNotIn("<b>", text)
        self.assertIn(r"\<b\>", text)
        self.assertIn(r"\|", text)
        for line in text.splitlines():
            self.assertTrue(line.startswith("- [**"))
            self.assertIn("](https://github.com/RonitShetty/", line)

    def test_md_text_truncates_and_flattens(self) -> None:
        out = gen.md_text("a\nb  " + "x" * 300, limit=20)
        self.assertNotIn("\n", out)
        self.assertTrue(out.endswith("…"))
        self.assertLessEqual(len(out), 20)

    def test_replace_section(self) -> None:
        readme = f"top\n{gen.START_MARKER}\nold\n{gen.END_MARKER}\nbottom\n"
        out = gen.replace_section(readme, "new")
        self.assertEqual(out, f"top\n{gen.START_MARKER}\nnew\n{gen.END_MARKER}\nbottom\n")
        self.assertEqual(gen.replace_section(out, "new"), out)  # idempotent

    def test_replace_section_requires_markers(self) -> None:
        for bad in ("no markers", f"{gen.END_MARKER}{gen.START_MARKER}", f"{gen.START_MARKER}{gen.START_MARKER}{gen.END_MARKER}"):
            with self.assertRaises(gen.ProfileError):
                gen.replace_section(bad, "x")


class RenderTests(unittest.TestCase):
    def test_cards_are_safe_svg(self) -> None:
        profile = gen.parse(FIXTURE)
        for theme in THEMES:
            assert_safe_svg(self, gen.render_activity(profile, theme))
            assert_safe_svg(self, gen.render_languages(profile, theme))

    def test_static_assets_are_safe_svg(self) -> None:
        for content in static.build().values():
            assert_safe_svg(self, content)

    def test_header_respects_reduced_motion(self) -> None:
        for theme in THEMES:
            self.assertIn("prefers-reduced-motion", static.render_header(theme))

    def test_cli_writes_nothing_on_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text("[{}]", encoding="utf-8")
            out = Path(tmp) / "out"
            code = gen.main(["--fixture", str(bad), "cards", "--out", str(out)])
            self.assertEqual(code, 1)
            self.assertFalse(out.exists())

    def test_cli_readme_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            readme = Path(tmp) / "README.md"
            readme.write_text(f"x\n{gen.START_MARKER}\n{gen.END_MARKER}\n", encoding="utf-8")
            fixture = str(ROOT / "tests" / "fixture.json")
            self.assertEqual(gen.main(["--fixture", fixture, "readme", "--file", str(readme)]), 0)
            first = readme.read_text(encoding="utf-8")
            self.assertIn("ronitshetty.github.io", first)
            self.assertEqual(gen.main(["--fixture", fixture, "readme", "--file", str(readme)]), 0)
            self.assertEqual(readme.read_text(encoding="utf-8"), first)

    def test_login_is_validated(self) -> None:
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "x"}, clear=True):
            code = gen.main(["--user", "bad/login", "cards", "--out", "unused"])
        self.assertEqual(code, 1)


class WorkflowTests(unittest.TestCase):
    def test_actions_are_pinned_to_full_shas(self) -> None:
        import re

        for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
            for line in wf.read_text(encoding="utf-8").splitlines():
                m = re.match(r"\s*(?:-\s*)?uses:\s*(\S+)", line)
                if not m or m.group(1).startswith("./"):
                    continue
                self.assertRegex(m.group(1), r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$", f"{wf.name}: {line.strip()}")
                self.assertRegex(line, r"#\s*v\d", f"{wf.name}: add a version comment: {line.strip()}")

    def test_workflows_default_to_least_privilege(self) -> None:
        for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
            text = wf.read_text(encoding="utf-8")
            self.assertRegex(text, r"(?m)^permissions:", f"{wf.name} needs top-level permissions")
            self.assertNotIn("write-all", text)
            self.assertNotIn("pull_request_target", text)


class ReadmeTests(unittest.TestCase):
    def test_readme_has_one_marker_pair(self) -> None:
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertEqual(text.count(gen.START_MARKER), 1)
        self.assertEqual(text.count(gen.END_MARKER), 1)

    def test_images_have_alt_text(self) -> None:
        import re

        text = (ROOT / "README.md").read_text(encoding="utf-8")
        for tag in re.findall(r"<img\b[^>]*>", text):
            self.assertRegex(tag, r'alt="[^"]{3,}"', tag)


if __name__ == "__main__":
    unittest.main()

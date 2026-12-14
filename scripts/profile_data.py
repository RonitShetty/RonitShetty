"""Generate the live parts of the GitHub profile from GitHub's own API.

One GraphQL query (paged) collects public activity, repositories and
languages. From it this script:

  cards   renders the activity and language cards (dark and light SVGs)
  readme  rewrites the "Recently shipped" list between the README markers

It uses only the Python standard library and the workflow's GITHUB_TOKEN, so
no third-party card service sits between the README and its images. On any
API or data problem it exits non-zero and writes nothing, so the last good
images and README stay in place.

Usage:
    GITHUB_TOKEN=... python3 scripts/profile_data.py cards --out dist
    GITHUB_TOKEN=... python3 scripts/profile_data.py readme --file README.md
    python3 scripts/profile_data.py --fixture tests/fixture.json cards --out dist
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from svgkit import write_if_changed  # noqa: E402
from theme import FONT_MONO, FONT_SANS, THEMES, Theme  # noqa: E402

API_URL = "https://api.github.com/graphql"
USER_AGENT = "profile-readme-generator"
MAX_PAGES = 10  # 1,000 repositories is far beyond this profile; stops runaway paging
TIMEOUT_S = 30
RETRIES = 3

LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
REPO_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")

START_MARKER = "<!-- RECENT:START -->"
END_MARKER = "<!-- RECENT:END -->"
RECENT_COUNT = 5
DESCRIPTION_MAX = 110
TOP_LANGUAGES = 5

QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    login
    pullRequests { totalCount }
    issues { totalCount }
    contributionsCollection {
      totalCommitContributions
      contributionCalendar { totalContributions }
    }
    repositories(
      first: 100
      after: $cursor
      ownerAffiliations: OWNER
      privacy: PUBLIC
      isFork: false
      orderBy: { field: PUSHED_AT, direction: DESC }
    ) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        name
        description
        isArchived
        pushedAt
        stargazerCount
        primaryLanguage { name }
        languages(first: 20, orderBy: { field: SIZE, direction: DESC }) {
          edges { size node { name } }
        }
      }
    }
  }
}
"""


class ProfileError(RuntimeError):
    """Raised for any problem that should stop the run without writing files."""


@dataclass(frozen=True)
class Repo:
    name: str
    description: str
    archived: bool
    pushed_at: datetime
    stars: int
    language: str | None
    languages: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class Profile:
    login: str
    contributions_last_year: int
    commits_last_year: int
    pull_requests: int
    issues: int
    public_repos: int
    repos: tuple[Repo, ...]

    @property
    def stars(self) -> int:
        return sum(r.stars for r in self.repos)


# --------------------------------------------------------------------------- API


def _post(token: str, variables: dict[str, Any]) -> dict[str, Any]:
    body = json.dumps({"query": QUERY, "variables": variables}).encode("utf-8")
    request = urllib.request.Request(
        API_URL,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
        },
    )
    last_error: Exception | None = None
    for attempt in range(1, RETRIES + 1):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            # Retry only on rate limiting and server errors; anything else is a bug.
            if err.code not in (403, 429) and err.code < 500:
                raise ProfileError(f"GitHub API returned HTTP {err.code}") from err
            last_error = err
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as err:
            last_error = err
        else:
            if payload.get("errors"):
                messages = "; ".join(str(e.get("message", e)) for e in payload["errors"])
                raise ProfileError(f"GitHub API error: {messages}")
            data = payload.get("data")
            if not isinstance(data, dict):
                raise ProfileError("GitHub API response had no data")
            return data
        if attempt < RETRIES:
            time.sleep(2**attempt)
    raise ProfileError(f"GitHub API unreachable after {RETRIES} attempts: {last_error}")


def fetch_pages(login: str, token: str) -> list[dict[str, Any]]:
    pages: list[dict[str, Any]] = []
    cursor: str | None = None
    for _ in range(MAX_PAGES):
        data = _post(token, {"login": login, "cursor": cursor})
        pages.append(data)
        user = data.get("user")
        if not user:
            raise ProfileError(f"GitHub user {login!r} not found")
        info = user["repositories"]["pageInfo"]
        if not info["hasNextPage"]:
            return pages
        cursor = info["endCursor"]
    raise ProfileError(f"More than {MAX_PAGES} pages of repositories; refusing to continue")


# ------------------------------------------------------------------------- Parse


def _int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ProfileError(f"Unexpected value for {field}: {value!r}")
    return value


def parse(pages: list[dict[str, Any]]) -> Profile:
    if not pages:
        raise ProfileError("No data")
    try:
        user = pages[0]["user"]
        collection = user["contributionsCollection"]
        repos: list[Repo] = []
        for page in pages:
            for node in page["user"]["repositories"]["nodes"]:
                if not node or not isinstance(node.get("name"), str):
                    continue
                languages = tuple(
                    (edge["node"]["name"], _int(edge["size"], "language size"))
                    for edge in node["languages"]["edges"]
                    if edge and edge.get("node") and isinstance(edge["node"].get("name"), str)
                )
                primary = node.get("primaryLanguage") or {}
                repos.append(
                    Repo(
                        name=node["name"],
                        description=node.get("description") or "",
                        archived=bool(node.get("isArchived")),
                        pushed_at=datetime.fromisoformat(node["pushedAt"].replace("Z", "+00:00")),
                        stars=_int(node["stargazerCount"], "stargazerCount"),
                        language=primary.get("name"),
                        languages=languages,
                    )
                )
        return Profile(
            login=user["login"],
            contributions_last_year=_int(
                collection["contributionCalendar"]["totalContributions"], "totalContributions"
            ),
            commits_last_year=_int(collection["totalCommitContributions"], "totalCommitContributions"),
            pull_requests=_int(user["pullRequests"]["totalCount"], "pullRequests"),
            issues=_int(user["issues"]["totalCount"], "issues"),
            public_repos=_int(user["repositories"]["totalCount"], "repositories"),
            repos=tuple(repos),
        )
    except (KeyError, TypeError, ValueError, AttributeError) as err:
        raise ProfileError(f"Unexpected API response shape: {err!r}") from err


def hidden_languages() -> frozenset[str]:
    """Languages to leave out of the chart, from PROFILE_HIDE_LANGUAGES (comma separated)."""
    raw = os.environ.get("PROFILE_HIDE_LANGUAGES", "")
    return frozenset(name.strip().lower() for name in raw.split(",") if name.strip())


def top_languages(profile: Profile, limit: int = TOP_LANGUAGES) -> list[tuple[str, float]]:
    hidden = hidden_languages()
    totals: dict[str, int] = {}
    for repo in profile.repos:
        for name, size in repo.languages:
            if name.lower() in hidden:
                continue
            totals[name] = totals.get(name, 0) + size
    grand = sum(totals.values())
    if grand == 0:
        raise ProfileError("No language data in public repositories")
    ranked = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))
    top = ranked[:limit]
    other = sum(size for _, size in ranked[limit:])
    result = [(name, size * 100 / grand) for name, size in top]
    if other:
        result.append(("Other", other * 100 / grand))
    return result


def recent_repos(profile: Profile, count: int = RECENT_COUNT) -> list[Repo]:
    skip = {profile.login.lower()}
    picked = [
        r
        for r in profile.repos
        if not r.archived and r.name.lower() not in skip and REPO_NAME_RE.match(r.name)
    ]
    picked.sort(key=lambda r: r.pushed_at, reverse=True)
    return picked[:count]


# ------------------------------------------------------------------------ Render


def _fmt(n: int) -> str:
    return f"{n:,}"


def _card_frame(t: Theme, width: int, height: int, title: str, desc: str, body: list[str]) -> str:
    return (
        "\n".join(
            [
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
                f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
                f'<title id="title">{escape(title)}</title>',
                f'<desc id="desc">{escape(desc)}</desc>',
                f"<style>.mono {{ font-family: {FONT_MONO}; }} .sans {{ font-family: {FONT_SANS}; }}</style>",
                f'<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="14" fill="{t.bg}" '
                f'stroke="{t.line}" stroke-opacity="{t.line_opacity * 1.5:.2f}"/>',
                f'<text x="24" y="38" class="mono" font-size="12" letter-spacing=".08em" '
                f'fill="{t.gold}">{escape(title.upper())}</text>',
                f'<rect x="24" y="48" width="36" height="2" rx="1" fill="{t.gold}"/>',
                *body,
                "</svg>",
            ]
        )
        + "\n"
    )


def render_activity(profile: Profile, t: Theme) -> str:
    width, height = 495, 220
    rows = [
        ("Contributions, last 12 months", profile.contributions_last_year),
        ("Commits, last 12 months", profile.commits_last_year),
        ("Pull requests", profile.pull_requests),
        ("Issues", profile.issues),
        ("Stars earned", profile.stars),
        ("Public repositories", profile.public_repos),
    ]
    body: list[str] = []
    y = 82
    for label, value in rows:
        body.append(
            f'<text x="24" y="{y}" class="sans" font-size="14" fill="{t.muted}">{escape(label)}</text>'
            f'<text x="{width - 24}" y="{y}" text-anchor="end" class="mono" font-size="14" '
            f'font-weight="600" fill="{t.ink}">{_fmt(value)}</text>'
        )
        y += 24
    desc = "; ".join(f"{label}: {_fmt(value)}" for label, value in rows)
    return _card_frame(t, width, height, "GitHub activity", desc, body)


def render_languages(profile: Profile, t: Theme) -> str:
    width, height = 495, 220
    langs = top_languages(profile)
    shades = [t.gold, t.ramp[3], t.ramp[2], t.muted, t.dim]
    bar_x, bar_y, bar_w, bar_h = 24, 70, width - 48, 10

    body = [
        f'<clipPath id="bar"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5"/></clipPath>',
        f'<rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5" fill="{t.ramp[0]}"/>',
        '<g clip-path="url(#bar)">',
    ]
    x = float(bar_x)
    def shade(i: int, name: str) -> str:
        return t.neutral if name == "Other" else shades[i % len(shades)]

    for i, (name, pct) in enumerate(langs):
        w = bar_w * pct / 100
        body.append(
            f'<rect x="{x:.2f}" y="{bar_y}" width="{max(w, 0):.2f}" height="{bar_h}" '
            f'fill="{shade(i, name)}"/>'
        )
        x += w
    body.append("</g>")

    col_w = (width - 48) / 2
    for i, (name, pct) in enumerate(langs):
        col, row = divmod(i, 3)
        cx = 24 + col * col_w
        cy = 118 + row * 30
        body.append(
            f'<circle cx="{cx + 5:.1f}" cy="{cy - 4.5:.1f}" r="5" fill="{shade(i, name)}"/>'
            f'<text x="{cx + 18:.1f}" y="{cy}" class="sans" font-size="14" fill="{t.ink}">{escape(name)}</text>'
            f'<text x="{cx + col_w - 16:.1f}" y="{cy}" text-anchor="end" class="mono" font-size="13" '
            f'fill="{t.muted}">{pct:.1f}%</text>'
        )
    desc = "; ".join(f"{name} {pct:.1f}%" for name, pct in langs)
    return _card_frame(t, width, height, "Most used languages", desc, body)


_MD_SPECIAL = re.compile(r"([\\`*_{}\[\]<>()#+!|~])")


def md_text(text: str, limit: int = DESCRIPTION_MAX) -> str:
    """Make untrusted repository text safe to place inline in Markdown."""
    text = " ".join(text.split())  # collapse newlines and runs of spaces
    text = "".join(ch for ch in text if ch.isprintable())
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    text = text.replace("&", "&amp;")
    return _MD_SPECIAL.sub(r"\\\1", text)


def render_recent(profile: Profile) -> str:
    repos = recent_repos(profile)
    if not repos:
        raise ProfileError("No public repositories to list")
    lines = []
    for repo in repos:
        url = f"https://github.com/{profile.login}/{repo.name}"
        parts = [f"[**{md_text(repo.name)}**]({url})"]
        if repo.language:
            parts.append(md_text(repo.language, 40))
        if repo.description:
            parts.append(md_text(repo.description))
        parts.append(repo.pushed_at.astimezone(timezone.utc).strftime("%b %Y"))
        lines.append("- " + " · ".join(parts))
    return "\n".join(lines)


def replace_section(readme: str, content: str) -> str:
    if readme.count(START_MARKER) != 1 or readme.count(END_MARKER) != 1:
        raise ProfileError("README must contain each RECENT marker exactly once")
    start = readme.index(START_MARKER) + len(START_MARKER)
    end = readme.index(END_MARKER)
    if end < start:
        raise ProfileError("RECENT markers are in the wrong order")
    return readme[:start] + "\n" + content + "\n" + readme[end:]


# --------------------------------------------------------------------------- CLI


def load_profile(args: argparse.Namespace) -> Profile:
    if args.fixture:
        pages = json.loads(Path(args.fixture).read_text(encoding="utf-8"))
        return parse(pages)
    login = args.user or os.environ.get("PROFILE_USER") or os.environ.get("GITHUB_REPOSITORY_OWNER", "")
    if not LOGIN_RE.match(login):
        raise ProfileError("Set a valid GitHub login with --user or PROFILE_USER")
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        raise ProfileError("GITHUB_TOKEN is not set")
    return parse(fetch_pages(login, token))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate live profile content.")
    parser.add_argument("--user", help="GitHub login (default: PROFILE_USER or repository owner)")
    parser.add_argument("--fixture", help="read API pages from a JSON file instead of the API")
    sub = parser.add_subparsers(dest="command", required=True)
    cards = sub.add_parser("cards", help="render activity and language cards")
    cards.add_argument("--out", required=True, type=Path)
    readme = sub.add_parser("readme", help="update the Recently shipped list")
    readme.add_argument("--file", required=True, type=Path)
    args = parser.parse_args(argv)

    try:
        profile = load_profile(args)
        if args.command == "cards":
            # Render everything first, then write, so a failure writes nothing.
            files = {}
            for theme in THEMES:
                files[args.out / f"activity-{theme.name}.svg"] = render_activity(profile, theme)
                files[args.out / f"languages-{theme.name}.svg"] = render_languages(profile, theme)
            for path, content in files.items():
                write_if_changed(path, content)
            print(f"Rendered {len(files)} cards for {profile.login} into {args.out}")
        else:
            original = args.file.read_text(encoding="utf-8")
            updated = replace_section(original, render_recent(profile))
            changed = write_if_changed(args.file, updated)
            print("README updated" if changed else "README already up to date")
    except ProfileError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Daily profile refresher for pranshup04.

Fetches contribution calendar, streaks, 30-day activity, and external open-source PRs,
renders dark/light SVGs (kpi.svg, stats.svg, graph.svg), and updates the OSS ledger in README.md.

Uses GITHUB_TOKEN (GraphQL) in GitHub Actions; works locally via public GitHub endpoints
with an offline fallback cache only if unauthenticated local rate limits are hit.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

from theme import ROOT, THEMES, approx_width, card, esc, svg_doc, write_asset

USER = "pranshup04"
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
TODAY = dt.datetime.now(IST).date()
W = 840
TOP_N = 10

# Exclude self-owned repos, class practicals, and team hackathon/college repos from the external OSS ledger.
EXCLUDE_OWNERS = {
    "pranshup04",
    "shaurya212121",
    "vivs24307-maker",
    "diyan4444",
    "projectx-vjti",
    "nihira20",
}

# Descriptive summaries for standout PRs so the OSS ledger reads like a resume, not raw commit noise.
PR_SUMMARIES: dict[tuple[str, int], str] = {
    ("internetarchive/openlibrary", 14581): "Closed async PostgreSQL pool in fixture teardown to prevent pytest-asyncio runner hangs",
    ("internetarchive/openlibrary", 14560): "Removed dead /search/languages endpoint referencing a missing template (HTTP 500 fix)",
    ("internetarchive/openlibrary", 14500): "Normalized prefixed/zero-padded OCLC numbers in imports to prevent duplicate editions",
    ("internetarchive/openlibrary", 14314): "Converted 140 verified Obsidian wikilinks to relative Markdown links across 27 docs",
    ("internetarchive/openlibrary", 14596): "Replaced sequential Archive.org metadata lookups with bounded async concurrency in /api/volumes",
    ("internetarchive/openlibrary", 14839): "Expanded missing-cover placeholder & aligned RTL/LTR search result layout",
    ("PecanProject/pecan", 4262): "Relocated workflow.R from web/ to scripts/ across CI, Dockerfiles, tests, and docs",
    ("PecanProject/pecan", 4277): "Fixed DT::datatable(escape = FALSE) argument placement to restore bold meteorology headers",
    ("json-schema-org/JSON-Schema-Test-Suite", 1272): "Updated contributor validation test instructions and legacy compatibility guide",
}

# Used ONLY when running locally without GITHUB_TOKEN and hitting unauthenticated rate limits.
OFFLINE_FALLBACK_PRS = [
    {"repo": "internetarchive/openlibrary", "owner": "internetarchive", "number": 14581, "title": "Close integration test async DB pool in fixture teardown", "url": "https://github.com/internetarchive/openlibrary/pull/14581", "stars": 6995, "state": "closed", "is_merged": True, "review_status": "merged", "opened": "2026-11-18"},
    {"repo": "internetarchive/openlibrary", "owner": "internetarchive", "number": 14560, "title": "Remove dead endpoint /search/languages", "url": "https://github.com/internetarchive/openlibrary/pull/14560", "stars": 6995, "state": "closed", "is_merged": True, "review_status": "merged", "opened": "2026-11-18"},
    {"repo": "internetarchive/openlibrary", "owner": "internetarchive", "number": 14500, "title": "Normalize OCLC numbers in import records to prevent duplicate editions", "url": "https://github.com/internetarchive/openlibrary/pull/14500", "stars": 6995, "state": "closed", "is_merged": True, "review_status": "merged", "opened": "2026-11-16"},
    {"repo": "internetarchive/openlibrary", "owner": "internetarchive", "number": 14314, "title": "docs: convert verified Obsidian wikilinks to relative Markdown links", "url": "https://github.com/internetarchive/openlibrary/pull/14314", "stars": 6995, "state": "closed", "is_merged": True, "review_status": "merged", "opened": "2026-11-06"},
    {"repo": "PecanProject/pecan", "owner": "PecanProject", "number": 4262, "title": "Relocate workflow.R from web/ to scripts/", "url": "https://github.com/PecanProject/pecan/pull/4262", "stars": 255, "state": "closed", "is_merged": True, "review_status": "merged", "opened": "2026-11-19"},
    {"repo": "json-schema-org/JSON-Schema-Test-Suite", "owner": "json-schema-org", "number": 1272, "title": "docs: update contributor test instructions", "url": "https://github.com/json-schema-org/JSON-Schema-Test-Suite/pull/1272", "stars": 761, "state": "open", "is_merged": False, "review_status": "approved", "opened": "2026-11-11"},
    {"repo": "PecanProject/pecan", "owner": "PecanProject", "number": 4277, "title": "docs: render preferred meteorology variables in bold", "url": "https://github.com/PecanProject/pecan/pull/4277", "stars": 255, "state": "open", "is_merged": False, "review_status": "approved", "opened": "2026-11-25"},
    {"repo": "internetarchive/openlibrary", "owner": "internetarchive", "number": 14596, "title": "Fetch Archive.org metadata concurrently for /api/volumes (#14593)", "url": "https://github.com/internetarchive/openlibrary/pull/14596", "stars": 6995, "state": "open", "is_merged": False, "review_status": "ci-approved", "opened": "2026-11-19"},
    {"repo": "internetarchive/openlibrary", "owner": "internetarchive", "number": 14839, "title": "Fix search placeholder cover alignment and sizing", "url": "https://github.com/internetarchive/openlibrary/pull/14839", "stars": 6995, "state": "open", "is_merged": False, "review_status": "ci-approved", "opened": "2026-12-01"},
]


# --------------------------------------------------------------------------- HTTP & GraphQL

def _req(url: str, data: bytes | None = None, accept: str = "application/vnd.github+json") -> str:
    headers = {"User-Agent": f"{USER}-profile-bot", "Accept": accept}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", errors="replace")


def api(path: str) -> dict:
    return json.loads(_req("https://api.github.com" + path))


def gql(query: str, variables: dict) -> dict:
    body = json.dumps({"query": query, "variables": variables}).encode()
    out = json.loads(_req("https://api.github.com/graphql", data=body))
    if out.get("errors"):
        raise RuntimeError(out["errors"])
    return out["data"]


# --------------------------------------------------------------------------- Data Fetching

def fetch_calendar() -> dict[dt.date, int]:
    """Fetch daily contribution counts over the past year."""
    start = TODAY - dt.timedelta(days=365)
    days: dict[dt.date, int] = {}

    if TOKEN:
        q = """
        query($u:String!, $f:DateTime!, $t:DateTime!) {
          user(login:$u) {
            contributionsCollection(from:$f, to:$t) {
              contributionCalendar {
                weeks {
                  contributionDays { date contributionCount }
                }
              }
            }
          }
        }
        """
        data = gql(q, {"u": USER, "f": f"{start}T00:00:00Z", "t": f"{TODAY}T23:59:59Z"})
        for wk in data["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for day in wk["contributionDays"]:
                days[dt.date.fromisoformat(day["date"])] = day["contributionCount"]
        return days

    # Public HTML fallback (does not consume REST API quota)
    page = _req(f"https://github.com/users/{USER}/contributions?from={start}&to={TODAY}", accept="text/html")
    dates = dict(re.findall(r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*?id="([^"]+)"', page))
    ids = {v: k for k, v in dates.items()}
    for cid, txt in re.findall(r'<tool-tip[^>]*for="([^"]+)"[^>]*>([^<]*)</tool-tip>', page):
        if cid in ids:
            m = re.match(r"\s*(\d+|No) contribution", txt)
            days[dt.date.fromisoformat(ids[cid])] = 0 if not m or m.group(1) == "No" else int(m.group(1))
    return days


def _classify_open_review(reviews: list[tuple[str, str]], decision: str | None = None) -> str:
    if decision == "APPROVED":
        return "approved"
    human_approved = any(state == "APPROVED" and not login.endswith("[bot]") and not login.endswith("-bot") for login, state in reviews)
    if human_approved:
        return "approved"
    bot_approved = any(state == "APPROVED" for _, state in reviews)
    if bot_approved:
        return "ci-approved"
    return "in review"


def fetch_pull_requests() -> list[dict]:
    """Fetch external merged and open PRs authored by USER."""
    if TOKEN:
        q = """
        query($q:String!) {
          search(query:$q, type:ISSUE, first:100) {
            nodes {
              ... on PullRequest {
                number
                title
                url
                state
                merged
                createdAt
                reviewDecision
                repository {
                  nameWithOwner
                  stargazerCount
                  owner { login }
                }
                reviews(last: 20) {
                  nodes {
                    state
                    author { login }
                  }
                }
              }
            }
          }
        }
        """
        data = gql(q, {"q": f"author:{USER} type:pr -user:{USER}"})
        prs = []
        for node in data["search"]["nodes"]:
            if not node:
                continue
            repo = node["repository"]["nameWithOwner"]
            owner = node["repository"]["owner"]["login"]
            if owner.lower() in EXCLUDE_OWNERS:
                continue
            merged = bool(node["merged"])
            state = node["state"].lower()
            if not merged and state != "open":
                continue
            reviews = [
                ((r.get("author") or {}).get("login", ""), r["state"])
                for r in (node.get("reviews") or {}).get("nodes", [])
            ]
            review_status = "merged" if merged else _classify_open_review(reviews, node.get("reviewDecision"))
            prs.append({
                "repo": repo,
                "owner": owner,
                "number": node["number"],
                "title": node["title"],
                "url": node["url"],
                "stars": node["repository"]["stargazerCount"],
                "state": state,
                "is_merged": merged,
                "review_status": review_status,
                "opened": node["createdAt"][:10],
            })
        return _sort_prs(prs)

    # Unauthenticated local REST fallback
    try:
        q = urllib.parse.quote(f"author:{USER} type:pr -user:{USER}")
        items = api(f"/search/issues?q={q}&per_page=100")["items"]
        stars_cache: dict[str, int] = {}
        prs = []
        for it in items:
            repo = it["repository_url"].split("/repos/")[1]
            owner = repo.split("/")[0]
            if owner.lower() in EXCLUDE_OWNERS:
                continue
            merged = bool((it.get("pull_request") or {}).get("merged_at"))
            if not merged and it["state"] != "open":
                continue
            if repo not in stars_cache:
                stars_cache[repo] = api(f"/repos/{repo}")["stargazers_count"]
            review_status = "merged"
            if not merged:
                revs = api(f"/repos/{repo}/pulls/{it['number']}/reviews")
                review_status = _classify_open_review([(r["user"]["login"], r["state"]) for r in revs])
            prs.append({
                "repo": repo,
                "owner": owner,
                "number": it["number"],
                "title": it["title"],
                "url": it["html_url"],
                "stars": stars_cache[repo],
                "state": it["state"],
                "is_merged": merged,
                "review_status": review_status,
                "opened": it["created_at"][:10],
            })
        return _sort_prs(prs)
    except (urllib.error.URLError, urllib.error.HTTPError) as exc:
        print(f"Local REST fetch skipped ({exc}); using cached PR snapshot.")
        return _sort_prs(list(OFFLINE_FALLBACK_PRS))


def _sort_prs(prs: list[dict]) -> list[dict]:
    tier = {"merged": 3, "approved": 2, "ci-approved": 1, "in review": 0}
    prs.sort(key=lambda p: (tier.get(p["review_status"], 0), p["stars"], p["opened"]), reverse=True)
    return prs


# --------------------------------------------------------------------------- Stats Math

def compute_streaks(days: dict[dt.date, int], today: dt.date) -> tuple[tuple[int, dt.date | None, dt.date | None], tuple[int, dt.date | None, dt.date | None]]:
    seq = sorted(days)
    longest = (0, None, None)
    cur_len, cur_start = 0, None
    for d in seq:
        if days[d] > 0:
            cur_start = d if cur_len == 0 else cur_start
            cur_len += 1
            if cur_len >= longest[0]:
                longest = (cur_len, cur_start, d)
        else:
            cur_len = 0

    d = today if days.get(today, 0) > 0 else today - dt.timedelta(days=1)
    end, n = d, 0
    while days.get(d, 0) > 0:
        n += 1
        d -= dt.timedelta(days=1)
    current = (n, d + dt.timedelta(days=1) if n else None, end if n else None)
    return current, longest


def fmt_date(d: dt.date | None, year: bool = False) -> str:
    if not d:
        return "—"
    return d.strftime("%b %d, %Y" if year else "%b %d").replace(" 0", " ")


def fmt_range(a: dt.date | None, b: dt.date | None) -> str:
    if not a:
        return "active streak ready"
    if a == b:
        return fmt_date(a, True)
    return f"{fmt_date(a, a.year != b.year)} – {fmt_date(b, True)}"


# --------------------------------------------------------------------------- SVG Renderers

ANIM_CSS = (
    ".fi{animation:fi .7s cubic-bezier(.2,.8,.2,1) both}"
    "@keyframes fi{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}"
    ".ring{stroke-dasharray:1;stroke-dashoffset:1;animation:ring 1.5s .25s cubic-bezier(.4,0,.2,1) forwards}"
    "@keyframes ring{to{stroke-dashoffset:0}}"
    "@media (prefers-reduced-motion:reduce){.ring{stroke-dashoffset:0}}"
    ".fl{transform-origin:50% 100%;transform-box:fill-box;animation:fl 1.4s ease-in-out infinite alternate}"
    "@keyframes fl{from{transform:scale(1,1) rotate(-2deg)}to{transform:scale(.92,1.08) rotate(2deg)}}"
)


def kpi_svg(t: dict[str, str], merged_n: int, open_n: int, org_n: int, total_contribs: int) -> str:
    """Render 4-tile live KPI strip."""
    h = 114
    tiles = [
        (str(merged_n), "PRs Merged", "Open Library · PEcAn", t["mint"]),
        (str(open_n), "Open / Approved", "JSON Schema · PEcAn · OL", t["cyan"]),
        (str(org_n), "Open-Source Orgs", "external repositories", t["amber"]),
        (f"{total_contribs:,}", "Contributions (1Y)", "auto-synced daily", t["text"]),
    ]
    tw, gap = 198, 16
    b = []
    for i, (val, label, sub, col) in enumerate(tiles):
        x = i * (tw + gap)
        b.append(f'<g class="fi" style="animation-delay:{i * 0.1:.2f}s">')
        b.append(f'<rect x="{x + 0.5}" y="0.5" width="{tw - 1}" height="{h - 1}" rx="12" fill="{t["card"]}" stroke="{t["line"]}"/>')
        b.append(f'<rect x="{x + 16}" y="14" width="28" height="3" rx="1.5" fill="{col}"/>')
        b.append(f'<text class="m" x="{x + 16}" y="52" font-size="30" font-weight="700" fill="{col}">{esc(val)}</text>')
        b.append(f'<text class="s" x="{x + 16}" y="77" font-size="13" font-weight="600" fill="{t["text"]}">{esc(label)}</text>')
        b.append(f'<text class="m" x="{x + 16}" y="97" font-size="10.5" fill="{t["muted"]}">{esc(sub)}</text>')
        b.append("</g>")
    return svg_doc(W, h, "".join(b), f"{merged_n} PRs merged, {open_n} open/approved, {org_n} orgs, {total_contribs} contributions", css=ANIM_CSS)


def _flame(t: dict[str, str], cx: int, cy: int) -> str:
    return (
        f'<g transform="translate({cx} {cy}) scale(0.82)">'
        f'<path class="fl" d="M0 -22 C 9 -12 14 -4 12 6 C 10 14 4 18 0 18 C -4 18 -10 14 -12 6 C -13 -1 -9 -7 -5 -10 C -4 -4 -2 -1 1 0 C 0 -8 -2 -14 0 -22 Z" fill="{t["mint"]}"/>'
        f'<path class="fl" style="animation-delay:-.4s" d="M0 2 C 4 5 6 9 5 12 C 4 15 2 16 0 16 C -2 16 -5 14 -5 11 C -5 8 -2 6 0 2 Z" fill="{t["amber"]}"/>'
        "</g>"
    )


def stats_svg(t: dict[str, str], total: int, first: dt.date | None, cur: tuple, lon: tuple) -> str:
    """Render 3-column contributions & streak card."""
    h = 204
    b = [card(W, h, t)]
    for x in (280, 560):
        b.append(f'<line x1="{x}" y1="30" x2="{x}" y2="{h - 30}" stroke="{t["line"]}"/>')

    b.append(
        f'<g class="fi" style="animation-delay:.1s">'
        f'<text class="m" x="140" y="96" font-size="38" font-weight="700" fill="{t["text"]}" text-anchor="middle">{total:,}</text>'
        f'<text class="s" x="140" y="132" font-size="14" font-weight="600" fill="{t["text"]}" text-anchor="middle">Contributions (1Y)</text>'
        f'<text class="m" x="140" y="156" font-size="11.5" fill="{t["muted"]}" text-anchor="middle">{esc(fmt_date(first, True))} – present</text>'
        f"</g>"
    )

    cx, cy, r = 420, 84, 42
    b.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{t["line"]}" stroke-width="6"/>')
    b.append(f'<circle class="ring" pathLength="1" cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{t["mint"]}" stroke-width="6" stroke-linecap="round" transform="rotate(-90 {cx} {cy})"/>')
    b.append(f'<rect x="{cx - 15}" y="{cy - r - 20}" width="30" height="28" fill="{t["card"]}"/>')
    b.append(_flame(t, cx, cy - r - 5))
    b.append(
        f'<g class="fi" style="animation-delay:.3s">'
        f'<text class="m" x="{cx}" y="{cy + 12}" font-size="34" font-weight="700" fill="{t["text"]}" text-anchor="middle">{cur[0]}</text>'
        f'<text class="s" x="{cx}" y="{cy + 68}" font-size="14" font-weight="600" fill="{t["mint"]}" text-anchor="middle">Current Streak</text>'
        f'<text class="m" x="{cx}" y="{cy + 92}" font-size="11.5" fill="{t["muted"]}" text-anchor="middle">{esc(fmt_range(cur[1], cur[2]))}</text>'
        f"</g>"
    )

    b.append(
        f'<g class="fi" style="animation-delay:.5s">'
        f'<text class="m" x="700" y="96" font-size="38" font-weight="700" fill="{t["cyan"]}" text-anchor="middle">{lon[0]}</text>'
        f'<text class="s" x="700" y="132" font-size="14" font-weight="600" fill="{t["text"]}" text-anchor="middle">Longest Streak</text>'
        f'<text class="m" x="700" y="156" font-size="11.5" fill="{t["muted"]}" text-anchor="middle">{esc(fmt_range(lon[1], lon[2]))}</text>'
        f"</g>"
    )
    b.append(f'<text class="m" x="{W - 20}" y="{h - 12}" font-size="10.5" fill="{t["faint"]}" text-anchor="end">updated {TODAY:%d %b %Y} · IST</text>')
    return svg_doc(W, h, "".join(b), f"{total} contributions, current streak {cur[0]} days, longest streak {lon[0]} days", css=ANIM_CSS)


def _smooth_path(pts: list[tuple[float, float]]) -> str:
    d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for i in range(len(pts) - 1):
        p0 = pts[i - 1] if i else pts[i]
        p1, p2 = pts[i], pts[i + 1]
        p3 = pts[i + 2] if i + 2 < len(pts) else p2
        lo, hi = min(p1[1], p2[1]), max(p1[1], p2[1])
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, min(max(p1[1] + (p2[1] - p0[1]) / 6, lo), hi))
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, min(max(p2[1] - (p3[1] - p1[1]) / 6, lo), hi))
        d += f" C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}"
    return d


def graph_svg(t: dict[str, str], series: list[tuple[dt.date, int]]) -> str:
    """Render smooth 30-day contribution area chart."""
    h = 290
    x0, x1, y0, y1 = 54, W - 28, 86, 236
    vals = [c for _, c in series]
    total = sum(vals)
    peak = max(vals) if vals else 0
    top = max(4, -(-peak // 4) * 4)
    n = len(series)
    sx = lambda i: x0 + (x1 - x0) * i / max(1, n - 1)
    sy = lambda v: y1 - (y1 - y0) * v / top
    pts = [(sx(i), sy(v)) for i, v in enumerate(vals)]
    line = _smooth_path(pts)
    area = f"{line} L{x1},{y1} L{x0},{y1} Z"
    active = sum(1 for v in vals if v)
    pi = vals.index(peak) if peak else None

    css = ANIM_CSS + (
        ".ln{stroke-dasharray:1;stroke-dashoffset:1;animation:ln 2s .25s cubic-bezier(.4,0,.2,1) forwards}"
        "@keyframes ln{to{stroke-dashoffset:0}}"
        "@media (prefers-reduced-motion:reduce){.ln{stroke-dashoffset:0}}"
        ".ar{animation:ar 1.2s 1s ease both}@keyframes ar{from{opacity:0}to{opacity:1}}"
    )
    defs = (
        f'<linearGradient id="ga" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{t["cyan"]}" stop-opacity="0.34"/>'
        f'<stop offset="1" stop-color="{t["cyan"]}" stop-opacity="0"/>'
        f"</linearGradient>"
    )
    b = [card(W, h, t)]
    b.append(f'<text class="s" x="26" y="38" font-size="17" font-weight="600" fill="{t["text"]}">30-Day Contribution Telemetry</text>')
    sub = f"Last 30 days · {total} contributions" + (f" · peak {peak} on {fmt_date(series[pi][0])}" if pi is not None else "")
    b.append(f'<text class="m" x="26" y="60" font-size="11.5" fill="{t["muted"]}">{esc(sub)}</text>')

    x_cursor = W - 26
    for label, col in [(f"{total / max(1, n):.1f}/day", t["cyan"]), (f"{active}/30 active days", t["mint"])]:
        cw = approx_width(label, 11.0, mono=True) + 22
        x_cursor -= cw
        b.append(
            f'<rect x="{x_cursor:.1f}" y="24" width="{cw:.1f}" height="24" rx="12" '
            f'fill="{col}" fill-opacity="0.12" stroke="{col}" stroke-opacity="0.55"/>'
            f'<text class="m" x="{x_cursor + cw / 2:.1f}" y="40" font-size="11" fill="{col}" text-anchor="middle">{esc(label)}</text>'
        )
        x_cursor -= 8

    for k in range(5):
        v = top * k / 4
        y = sy(v)
        dash = "0" if k == 0 else "3 5"
        b.append(f'<line x1="{x0}" y1="{y:.1f}" x2="{x1}" y2="{y:.1f}" stroke="{t["line"]}" stroke-dasharray="{dash}"/>')
        b.append(f'<text class="m" x="{x0 - 10}" y="{y + 4:.1f}" font-size="10.5" fill="{t["faint"]}" text-anchor="end">{int(v)}</text>')

    for i, (d, _) in enumerate(series):
        if i % 5 == 0 or i == n - 1:
            b.append(f'<text class="m" x="{sx(i):.1f}" y="{y1 + 20}" font-size="10.5" fill="{t["muted"]}" text-anchor="middle">{esc(fmt_date(d))}</text>')

    b.append(f'<path class="ar" d="{area}" fill="url(#ga)"/>')
    b.append(f'<path class="ln" pathLength="1" d="{line}" fill="none" stroke="{t["cyan"]}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>')

    for px, py in pts:
        b.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="2.8" fill="{t["card"]}" stroke="{t["cyan"]}" stroke-width="1.6"/>')

    if pi is not None:
        px, py = pts[pi]
        b.append(
            f'<g class="ar"><circle cx="{px:.1f}" cy="{py:.1f}" r="4.8" fill="{t["amber"]}"/>'
            f'<text class="m" x="{px:.1f}" y="{py - 11:.1f}" font-size="11" font-weight="700" fill="{t["amber"]}" text-anchor="middle">{peak}</text></g>'
        )

    lx, ly = pts[-1]
    b.append(
        f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="5" fill="none" stroke="{t["mint"]}" stroke-width="2">'
        f'<animate attributeName="r" values="5;15" dur="2.2s" repeatCount="indefinite"/>'
        f'<animate attributeName="opacity" values=".9;0" dur="2.2s" repeatCount="indefinite"/></circle>'
        f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="4.5" fill="{t["mint"]}"/>'
    )
    b.append(f'<text class="m" x="{W - 20}" y="{h - 12}" font-size="10.5" fill="{t["faint"]}" text-anchor="end">updated {TODAY:%d %b %Y} · IST</text>')
    return svg_doc(W, h, "".join(b), f"30-Day Contribution Graph: {total} contributions", css=css, defs=defs)


# --------------------------------------------------------------------------- README OSS Table

def _format_stars(n: int) -> str:
    return f"{n / 1000:.1f}k".replace(".0k", "k") if n >= 1000 else str(n)


def _status_badge(status: str) -> str:
    styles = {
        "merged": ("merged", "8250df", "git-merge"),
        "approved": ("approved", "1a7f37", "github"),
        "ci-approved": ("ci--approved", "2da44e", "git-pull-request"),
        "in review": ("in%20review", "0969da", "git-pull-request"),
    }
    label, color, logo = styles.get(status, ("open", "0969da", "git-pull-request"))
    return f'<img src="https://img.shields.io/badge/{label}-{color}?style=flat-square&logo={logo}&logoColor=white" alt="{status}" />'


def _row_html(p: dict) -> str:
    key = (p["repo"], p["number"])
    summary = PR_SUMMARIES.get(key) or p["title"]
    summary = esc(summary)
    stars = _format_stars(p["stars"])
    return (
        "  <tr>\n"
        f'    <td><img src="https://github.com/{esc(p["owner"])}.png?size=40" width="18" height="18" align="absmiddle" /> '
        f'<a href="https://github.com/{esc(p["repo"])}"><b>{esc(p["repo"])}</b></a> <sub>({stars}★)</sub></td>\n'
        f'    <td><a href="{esc(p["url"])}"><b>#{p["number"]}</b></a> · {summary}</td>\n'
        f'    <td align="center">{_status_badge(p["review_status"])}</td>\n'
        "  </tr>"
    )


def render_oss_section(prs: list[dict]) -> str:
    merged_prs = [p for p in prs if p["is_merged"]]
    merged_count = len(merged_prs)
    open_count = len(prs) - merged_count
    orgs = len({p["owner"].lower() for p in prs})

    org_merged_counts: dict[str, int] = {}
    for p in merged_prs:
        name = p["repo"].split("/")[1]
        org_merged_counts[name] = org_merged_counts.get(name, 0) + 1
    merged_breakdown = ", ".join(f"{name}: {cnt}" for name, cnt in org_merged_counts.items())
    merged_note = f" ({esc(merged_breakdown)})" if merged_breakdown else ""

    top = prs[:TOP_N]
    rest = prs[TOP_N:]

    lines = [
        f"<p><b>{merged_count} Merged PRs</b>{merged_note} · "
        f"<b>{open_count} Open &amp; Approved/In-Review PRs</b> across <b>{orgs}</b> open-source organizations · "
        f"<sub>auto-synced daily</sub></p>",
        "",
        "<table>",
        "  <tr>",
        '    <th align="left">Repository</th>',
        '    <th align="left">Pull Request &amp; Engineering Impact</th>',
        '    <th align="center">Status</th>',
        "  </tr>",
    ]
    for p in top:
        lines.append(_row_html(p))
    lines.append("</table>")

    if rest:
        lines += [
            "",
            "<details>",
            f"<summary><b>More external pull requests ({len(rest)})</b></summary>",
            "",
            "<table>",
            '  <tr><th align="left">Repository</th><th align="left">Pull Request</th><th align="center">Status</th></tr>',
        ]
        for p in rest:
            lines.append(_row_html(p))
        lines += ["</table>", "", "</details>"]

    return "\n".join(lines)


def patch_readme(block: str) -> None:
    readme_path = os.path.join(ROOT, "README.md")
    content = open(readme_path, encoding="utf-8").read()
    updated = re.sub(
        r"(<!-- OSS:START -->)[\s\S]*?(<!-- OSS:END -->)",
        lambda m: f"{m.group(1)}\n{block}\n{m.group(2)}",
        content,
    )
    if updated != content:
        with open(readme_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(updated)


def main() -> None:
    days = fetch_calendar()
    end = max(days) if days else TODAY
    total = sum(days.values())
    first = min((d for d, c in days.items() if c > 0), default=None)
    cur, lon = compute_streaks(days, end)
    series = [(end - dt.timedelta(days=29 - i), days.get(end - dt.timedelta(days=29 - i), 0)) for i in range(30)]

    prs = fetch_pull_requests()
    merged_n = sum(1 for p in prs if p["is_merged"])
    open_n = sum(1 for p in prs if not p["is_merged"])
    org_n = len({p["owner"].lower() for p in prs})

    for name, theme in THEMES.items():
        write_asset("kpi.svg", name, kpi_svg(theme, merged_n, open_n, org_n, total))
        write_asset("stats.svg", name, stats_svg(theme, total, first, cur, lon))
        write_asset("graph.svg", name, graph_svg(theme, series))

    patch_readme(render_oss_section(prs))
    print(f"Refreshed profile: total={total} current={cur[0]} longest={lon[0]} merged={merged_n} open={open_n} orgs={org_n}")


if __name__ == "__main__":
    main()

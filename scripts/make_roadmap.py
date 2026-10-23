"""Draws the project roadmap as SVG. Edit NODES when status changes, then run:

  uv run python scripts/make_roadmap.py

Output: docs/context/claude/ROADMAP.svg. Source of truth for status is
docs/context/claude/MVP_BACKLOG.md; keep this file in step with it.
"""

from __future__ import annotations

import textwrap
from html import escape
from pathlib import Path

OUT = Path("docs/context/claude/ROADMAP.svg")
AS_OF = "2026-10-15"
FOOT = "126 tests pass · MVP-3 done · decisions D-001 to D-062"

W = 1500
SPINE = 750
SIDE_W = 450
LEFT_X = 50
RIGHT_X = W - 50 - SIDE_W

COLORS = {  # fill, stroke
    "done": ("#cdeccf", "#2e7d32"),
    "progress": ("#ffe58a", "#b58900"),
    "pending": ("#cfe0ff", "#2b5fb4"),
    "notstarted": ("#ececec", "#808080"),
}
LABEL = {
    "done": "COMPLETED",
    "progress": "IN PROGRESS",
    "pending": "PENDING",
    "notstarted": "NOT YET STARTED",
}

# mark: d = done, p = in progress / partly, o = not started, g = gap (unfinished)
NODES = [
    dict(
        title="Foundation: plan, decisions, research", status="progress",
        left_title="Tasks",
        left=[
            ("d", "Phase 0 and 1: requirements, environment (S-001)"),
            ("d", "Decision log D-001 to D-061, project state, backlog"),
            ("d", "Deep dives 1 and 2 with your notes (D-044 to D-051)"),
            ("d", "Deep dive 14: five decisions approved (D-052)"),
            ("p", "Deep dive 14: your notes on 3 questions (pending)"),
            ("o", "Research topics 3 to 13, one at a time"),
        ],
        right_title="Dependencies and notes",
        right=[
            ("Feeds", "every MVP; research order is D-026"),
            ("Gate", "encryption at rest before any other person's data (D-058)"),
            ("Open", "free GPU 16 to 24 GB (before stage 5); crisis handling; belief-practices list"),
        ],
    ),
    dict(
        title="MVP-0  Ingest and extract", status="done",
        left_title="Key tasks",
        left=[
            ("d", "Ingest: read-only originals by content hash (S-002)"),
            ("d", "Append-only intake registry, CLI ingest"),
            ("d", "Extract: TXT strict UTF-8 (S-003)"),
            ("d", "Pluggable extractors, pypdf for PDF (S-004, S-005)"),
            ("g", "Normalize stage not built yet (allowed by D-028)"),
        ],
        right_title="Dependencies and evidence",
        right=[
            ("Depends on", "Phase 1 environment"),
            ("Unlocks", "MVP-7 document pipeline"),
            ("Evidence", "35 tests; real 23-page PDF extracted"),
            ("Decisions", "D-021 to D-024, D-035"),
        ],
    ),
    dict(
        title="MVP-1  Memory record store", status="done",
        left_title="Key tasks",
        left=[
            ("d", "Records, versions, uses, evidence links, audit log"),
            ("d", "Namespaces: one SQLite file per user and space"),
            ("d", "Rules: recall never raises confidence; AI never writes user memory"),
            ("d", "Delete removes content, keeps audit; IDs never reused"),
            ("g", "Not yet: expiry enforcement, document evidence"),
        ],
        right_title="Dependencies and evidence",
        right=[
            ("Depends on", "D-042, D-043, D-044, D-048, D-058"),
            ("Unlocks", "MVP-2, 3, 6"),
            ("Evidence", "24 tests; 1M records 311 MB, 0.12 ms lookup (S-007)"),
        ],
    ),
    dict(
        title="MVP-2  Vector retrieval", status="done",
        left_title="Key tasks",
        left=[
            ("d", "Embedder: nomic-embed-text-v1.5, English (D-061)"),
            ("d", "TurboVec 4-bit + re-rank; NumPy exact fallback (D-054, D-059)"),
            ("d", "Hidden memories only on user-initiated search"),
            ("d", "eq-memory command line: add, search, delete"),
            ("d", "Meaning tests: synonyms and phrasings, real model"),
            ("g", "Search quality: right memory first 48%, top 10 88%"),
        ],
        right_title="Dependencies and evidence",
        right=[
            ("Depends on", "MVP-1; EXP-001 and EXP-002"),
            ("Unlocks", "MVP-3 scoring, MVP-6"),
            ("Evidence", "100k vectors 1.3 ms, recall 0.998 (S-008)"),
            ("Open", "real memories test, bulk import, hybrid search"),
        ],
    ),
    dict(
        title="MVP-3  Strength, fading, scoring", status="done",
        left_title="Key tasks",
        left=[
            ("d", "Accessibility from use times: ACT-R, d = 0.5, real hours"),
            ("d", "Floor for protected memories; empty use list handled"),
            ("d", "Staged ranking: gate, guards, relevance-led boost (D-062)"),
            ("d", "Three profiles by wording; breakdown on every result"),
            ("d", "Cleanup list that changes nothing; rule-based importance"),
            ("g", "Not yet: time filter, real-use tuning, AI importance"),
        ],
        right_title="Dependencies and evidence",
        right=[
            ("Depends on", "MVP-1, MVP-2; D-047, D-048, D-052"),
            ("Unlocks", "MVP-4, MVP-5"),
            ("Evidence", "126 tests; equal weights lost 24 to 46 points, new form within 1 (EXP-003)"),
        ],
    ),
    dict(
        title="MVP-4  Outcome learning", status="progress",
        marker="NEXT: needs your approval of scope",
        left_title="Key tasks",
        left=[
            ("o", "Rescorla-Wagner value updates per context"),
            ("o", "Silence never updates anything (D-041)"),
            ("o", "Adaptive learning rate; old patterns can return"),
        ],
        right_title="Dependencies",
        right=[
            ("Depends on", "MVP-3; D-036, D-041, D-047"),
            ("Unlocks", "MVP-5, agent lessons in MVP-6"),
        ],
    ),
    dict(
        title="MVP-5  Sleep consolidation", status="pending",
        left_title="Key tasks",
        left=[
            ("o", "Daily job plus manual run (D-052)"),
            ("o", "Merge duplicates, episodes to semantic memories with links"),
            ("o", "Enforce expiry; compact old use lists"),
            ("o", "List cleanup candidates; delete only with approval"),
        ],
        right_title="Dependencies",
        right=[
            ("Depends on", "MVP-3, MVP-4; D-031, D-047"),
            ("Unlocks", "slow learning (stage 5)"),
            ("Test", "running twice gives the same result"),
        ],
    ),
    dict(
        title="MVP-6  Project and agent memory", status="pending",
        left_title="Key tasks",
        left=[
            ("o", "Project memory: goals, decisions, progress, tasks, details"),
            ("o", "Agent memory: actions, results, errors, lessons"),
            ("o", "Separate update, priority and forgetting rules (D-056)"),
            ("o", "Shared storage and retrieval; separate namespaces"),
        ],
        right_title="Dependencies",
        right=[
            ("Depends on", "MVP-1, MVP-2; agent lessons need MVP-4, MVP-5"),
            ("Open", "sharing between projects; promoting lessons to personal memory"),
        ],
    ),
    dict(
        title="MVP-7  Document pipeline stages", status="notstarted",
        left_title="Key tasks",
        left=[
            ("o", "Normalize (may start earlier, D-028)"),
            ("o", "Quality, relevance, PII, duplicates, human review"),
            ("o", "Documents as evidence; bulk import into memory"),
        ],
        right_title="Dependencies",
        right=[
            ("Depends on", "MVP-0, MVP-1; memory MVPs 1 to 3 first (D-057)"),
            ("Open", "A- and B-items listed in the decision log"),
        ],
    ),
    dict(
        title="Later (not scheduled)", status="notstarted",
        left_title="Items",
        left=[
            ("o", "Slow learning: adapters, replay, EWC (needs GPU)"),
            ("o", "Weak-evidence check and psychologically informed guidance"),
            ("o", "Dataset 1 design, after the research"),
            ("o", "Crisis handling; belief-practices list"),
            ("o", "Multi-agent structure; training, evaluation, release"),
        ],
        right_title="Dependencies",
        right=[
            ("Depends on", "memory MVPs 1 to 5 and research topics"),
            ("Gate", "human review before any model release (D-031)"),
        ],
    ),
]

GAPS = [
    "Encryption at rest (gate before another person's data)",
    "Search quality on real memories (88% in top 10 on the synthetic test)",
    "Normalize stage and the rest of the document pipeline",
    "Docs 02 roadmap and 07 checklist are stale; this file and the backlog replace them for tracking",
    "Listed inconsistencies 1 to 5 and 7 to 10 in PROJECT_STATE.md",
    "Expiry and use-list compaction (MVP-5); document evidence (MVP-7)",
]

LINE = 17
PAD = 12
FONT = "Helvetica, Arial, sans-serif"


def wrap(text: str, width: int) -> list[str]:
    return textwrap.wrap(text, width) or [""]


def marker(kind: str, x: float, y: float) -> str:
    if kind == "d":
        return (f'<circle cx="{x}" cy="{y}" r="6" fill="#2e7d32"/>'
                f'<path d="M{x-3},{y} l2.2,2.4 l4,-4.6" stroke="#fff" stroke-width="1.8" '
                f'fill="none"/>')
    if kind == "p":
        return (f'<circle cx="{x}" cy="{y}" r="6" fill="#fff" stroke="#b58900" stroke-width="1.5"/>'
                f'<path d="M{x},{y-6} a6,6 0 0 1 0,12 z" fill="#b58900"/>')
    if kind == "g":
        return (f'<path d="M{x},{y-7} L{x+7},{y+6} L{x-7},{y+6} z" fill="#e8590c"/>'
                f'<text x="{x}" y="{y+5}" font-size="9" text-anchor="middle" fill="#fff" '
                f'font-family="{FONT}" font-weight="700">!</text>')
    return f'<circle cx="{x}" cy="{y}" r="6" fill="#fff" stroke="#6b6b6b" stroke-width="1.5"/>'


def side_box(x: int, y: int, title: str, rows: list[tuple[str, str]], kind: str,
             status: str) -> tuple[str, int]:
    """kind 'left' rows are (mark, text); kind 'right' rows are (label, text)."""
    fill, stroke = COLORS[status]
    out: list[str] = []
    cy = y + PAD + 14
    body: list[str] = []
    for a, b in rows:
        if kind == "left":
            lines = wrap(b, 52)
            body.append(marker(a, x + 22, cy - 4))
            for i, line in enumerate(lines):
                body.append(f'<text x="{x + 38}" y="{cy + i * LINE}" font-size="13" '
                            f'font-family="{FONT}" fill="#1a1a1a">{escape(line)}</text>')
        else:
            lines = wrap(b, 44)
            body.append(f'<text x="{x + 16}" y="{cy}" font-size="12" font-weight="700" '
                        f'font-family="{FONT}" fill="{stroke}">{escape(a)}</text>')
            for i, line in enumerate(lines):
                body.append(f'<text x="{x + 100}" y="{cy + i * LINE}" font-size="13" '
                            f'font-family="{FONT}" fill="#1a1a1a">{escape(line)}</text>')
        cy += len(lines) * LINE + 6
    height = cy - y + PAD - 6 + 22
    out.append(f'<rect x="{x}" y="{y}" width="{SIDE_W}" height="{height}" rx="8" '
               f'fill="#fff" stroke="{stroke}" stroke-width="1.6"/>')
    out.append(f'<text x="{x + SIDE_W / 2}" y="{y + 20}" font-size="14" font-weight="700" '
               f'text-anchor="middle" font-family="{FONT}" fill="#1a1a1a">{escape(title)}</text>')
    # shift body down by header height
    shifted = "".join(body)
    out.append(f'<g transform="translate(0,16)">{shifted}</g>')
    del fill
    return "".join(out), height + 16


def build() -> str:
    parts: list[str] = []
    y = 150
    spine_top = y - 20
    last_mid = y
    node_svgs: list[str] = []
    for node in NODES:
        left_svg, lh = side_box(LEFT_X, y, node["left_title"], node["left"], "left", node["status"])
        right_svg, rh = side_box(RIGHT_X, y, node["right_title"], node["right"], "right",
                                 node["status"])
        height = max(lh, rh, 110)
        mid = y + height / 2
        fill, stroke = COLORS[node["status"]]
        nw, nh = 330, 66
        nx, ny = SPINE - nw / 2, mid - nh / 2
        node_svgs.append(left_svg)
        node_svgs.append(right_svg)
        for x0, x1 in ((LEFT_X + SIDE_W, nx), (nx + nw, RIGHT_X)):
            node_svgs.append(f'<path d="M{x0},{mid} L{x1},{mid}" stroke="#3b6fd8" '
                             f'stroke-width="2" stroke-dasharray="2 5" stroke-linecap="round"/>')
        node_svgs.append(
            f'<rect x="{nx}" y="{ny}" width="{nw}" height="{nh}" rx="8" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="2.5"/>'
            f'<text x="{SPINE}" y="{mid - 4}" font-size="16" font-weight="700" '
            f'text-anchor="middle" font-family="{FONT}" fill="#111">{escape(node["title"])}</text>'
            f'<text x="{SPINE}" y="{mid + 17}" font-size="12" font-weight="700" '
            f'text-anchor="middle" font-family="{FONT}" fill="{stroke}">'
            f'{LABEL[node["status"]]}</text>'
        )
        if node.get("marker"):
            node_svgs.append(
                f'<rect x="{nx - 4}" y="{ny - 30}" width="{nw + 8}" height="24" rx="12" '
                f'fill="#d9480f"/><text x="{SPINE}" y="{ny - 13}" font-size="12" '
                f'font-weight="700" text-anchor="middle" font-family="{FONT}" '
                f'fill="#fff">{escape(node["marker"])}</text>'
            )
        last_mid = mid
        y += height + 60
    spine_bottom = last_mid
    parts.append(f'<path d="M{SPINE},{spine_top} L{SPINE},{spine_bottom}" stroke="#3b6fd8" '
                 f'stroke-width="3"/>')
    parts.extend(node_svgs)

    # gaps box
    gy = y + 10
    lines = [wrap(g, 150) for g in GAPS]
    gh = 52 + sum(len(l) for l in lines) * LINE + len(GAPS) * 6
    parts.append(f'<rect x="{LEFT_X}" y="{gy}" width="{W - 2 * LEFT_X}" height="{gh}" rx="8" '
                 f'fill="#fff4e6" stroke="#e8590c" stroke-width="1.8"/>')
    parts.append(f'<text x="{W / 2}" y="{gy + 26}" font-size="15" font-weight="700" '
                 f'text-anchor="middle" font-family="{FONT}">Missing or unfinished work (running list)</text>')
    cy = gy + 52
    for group in lines:
        parts.append(marker("g", LEFT_X + 24, cy - 4))
        for i, line in enumerate(group):
            parts.append(f'<text x="{LEFT_X + 42}" y="{cy + i * LINE}" font-size="13" '
                         f'font-family="{FONT}" fill="#1a1a1a">{escape(line)}</text>')
        cy += len(group) * LINE + 6
    total_h = int(gy + gh + 90)

    # header and legend (drawn last so they sit on top)
    head = [
        f'<text x="{W / 2}" y="46" font-size="30" font-weight="700" text-anchor="middle" '
        f'font-family="{FONT}">eq-self-awareness: build roadmap</text>',
        f'<text x="{W / 2}" y="74" font-size="14" text-anchor="middle" '
        f'font-family="{FONT}" fill="#444">One MVP at a time (D-057). '
        f'Status as of {AS_OF}.</text>',
        f'<text x="{W / 2}" y="94" font-size="13" text-anchor="middle" '
        f'font-family="{FONT}" fill="#444">{escape(FOOT)}</text>',
    ]
    lx, ly = LEFT_X, 40
    legend = [f'<rect x="{lx}" y="{ly}" width="330" height="86" rx="8" fill="#fff" '
              f'stroke="#999" stroke-width="1.2"/>']
    items = [("done", "Completed"), ("progress", "In progress"),
             ("pending", "Pending (scoped, waiting on a dependency)"),
             ("notstarted", "Not yet started")]
    for i, (st, label) in enumerate(items):
        f, s = COLORS[st]
        yy = ly + 18 + i * 18
        legend.append(f'<rect x="{lx + 12}" y="{yy - 10}" width="22" height="12" rx="3" '
                      f'fill="{f}" stroke="{s}" stroke-width="1.5"/>')
        legend.append(f'<text x="{lx + 44}" y="{yy}" font-size="12" font-family="{FONT}">'
                      f'{escape(label)}</text>')
    detail = (f'<rect x="{RIGHT_X}" y="40" width="{SIDE_W}" height="86" rx="8" fill="#fff" '
              f'stroke="#999" stroke-width="1.2"/>'
              f'<text x="{RIGHT_X + 14}" y="64" font-size="13" font-family="{FONT}">'
              f'Detailed plan, acceptance checks, reviews:</text>'
              f'<text x="{RIGHT_X + 14}" y="84" font-size="13" font-weight="700" '
              f'font-family="{FONT}">docs/context/claude/MVP_BACKLOG.md</text>'
              f'<text x="{RIGHT_X + 14}" y="106" font-size="12" font-family="{FONT}" '
              f'fill="#444">Status page: PROJECT_STATE.md</text>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{total_h}" '
           f'viewBox="0 0 {W} {total_h}"><rect width="100%" height="100%" fill="#fafafa"/>'
           + "".join(head) + "".join(legend) + detail + "".join(parts) + "</svg>")
    return svg


if __name__ == "__main__":
    OUT.write_text(build(), encoding="utf-8")
    print(f"wrote {OUT}")

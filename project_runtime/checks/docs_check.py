"""Check: process and specification documents have the required structure. Usage: docs_check.py workspaces|spec|banners"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
which = sys.argv[1] if len(sys.argv) > 1 else ""
problems: list[str] = []


def need(path: str, phrases: list[str]) -> None:
    p = ROOT / path
    if not p.exists():
        problems.append(f"missing {path}")
        return
    text = p.read_text()
    problems.extend(f"{path}: missing '{x}'" for x in phrases if x not in text)


if which == "workspaces":
    need("docs/process/WORKSPACES.md", ["## Main workspace", "## Debugging workspace", "## Session summary template", "DECISION_LOG.md", "docs/process/debug/"])
    s = sorted((ROOT / "docs/process/summaries").glob("*.md"))
    if not s:
        problems.append("no session summary has been written with the template")
    for f in s[:1]:
        need(str(f.relative_to(ROOT)), ["## Decisions made", "## Progress", "## Evidence added", "## Open questions", "## Next actions"])
elif which == "spec":
    need("docs/PROJECT_SPECIFICATION.md", ["## Purpose", "## Architecture", "## Mechanisms", "## Memory lifecycle", "## Identity", "## Relationships",
                                          "## Reasoning", "## Emotional understanding", "## Learning", "## Forgetting", "## Safety", "## Integrations", "## Evaluation"])
elif which == "banners":
    for f in ["docs/context/07_PROGRESS_CHECKLIST.md", "docs/context/02_MASTER_ROADMAP.md", "docs/context/claude/PROJECT_STATE.md", "docs/context/project/DASHBOARD.md"]:
        need(f, ["docs/design/00_READ_ME_FIRST.md", "docs/process/DASHBOARD_SYNC.md"])
else:
    print("usage: docs_check.py workspaces|spec|banners")
    sys.exit(2)
print(which, "problems:", problems or "none")
sys.exit(1 if problems else 0)

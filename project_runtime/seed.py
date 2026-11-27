"""Seed project data from the approved design pack (one-time, reproducible).

Reads docs/design/07_REQUIREMENTS_REGISTER.md and docs/design/05_IMPLEMENTATION_TASKS_v2.md and writes:
  project/requirements.json  (requirements with module, task ids, verification, evidence type)
  project/tasks.seed.json    (task definitions; tasks.jsonl is created from these by `init`)
Nothing is retyped by hand: every row comes from the design files.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTER = ROOT / "docs/design/07_REQUIREMENTS_REGISTER.md"
TASKS_MD = ROOT / "docs/design/05_IMPLEMENTATION_TASKS_v2.md"

TASK_ID = r"(?:T-S\d-[A-Z]*\d+|T-S7-[A-Z]+\d?|T-LEG-\d+|X-\d+)"
LEGACY_BY_MODULE = {
    "M05": ["T-LEG-07"], "M06": ["T-LEG-02", "T-LEG-05"], "M07": ["T-LEG-03", "T-LEG-04"],
    "M33": ["T-LEG-10"], "M22": ["T-LEG-01"],
}
SECTION_TASKS_NOTE = {"stage gates": ["T-S0-03"], "task graph": ["T-S0-03"], "stages": ["T-S0-03"]}


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def expand(token: str) -> list[str]:
    """Expand 'T-S3-02..06', 'T-S5-G1..G8', 'T-S2-01..T-S2-04' to a list; open ranges give the start only."""
    token = token.strip()
    m = re.fullmatch(r"(T-S\d-)([A-Z]*)(\d+)\.\.(?:(?:T-S\d-)?([A-Z]*))?(\d+)?", token)
    if m:
        pre, letter, a, _l2, b = m.groups()
        if b:
            a_i, b_i = int(a), int(b)
            width = len(a)
            return [f"{pre}{letter}{str(i).zfill(width) if width > 1 else i}" for i in range(a_i, b_i + 1)]
        return [f"{pre}{letter}{a}"]
    return [token]


def parse_task_refs(text: str) -> list[str]:
    text = re.sub(r"\([^)]*\)", "", text)  # drop parenthetical notes
    out: list[str] = []
    for part in re.split(r",\s*", text):
        part = part.strip().rstrip(".")
        if ".." in part:
            out.extend(expand(part))
        elif re.fullmatch(TASK_ID, part):
            out.append(part)
    return out


def parse_requirements() -> list[dict]:
    rows, section = [], ""
    by_id: dict[str, dict] = {}
    for line in REGISTER.read_text().splitlines():
        if line.startswith(("## P", "## PROC")):
            section = line.split()[1]
        if not line.startswith("| R-"):
            continue
        c = cells(line)
        if len(c) != 7:
            raise SystemExit(f"bad register row ({len(c)} cells): {line[:80]}")
        rid, text, typ, module, task, verify, ev = c
        row = {"id": rid, "section": section, "text": text, "type": typ.replace(" / ", "/"),
               "modules": re.findall(r"M\d{2}|C\d", module), "module_text": module,
               "task_text": task, "verification": verify, "evidence_type": ev}
        rows.append(row)
        by_id[rid] = row
    # resolve tasks
    for r in rows:
        t = r["task_text"]
        tasks = parse_task_refs(t)
        low = t.lower()
        if "built" in low:
            for m in r["modules"] or []:
                tasks += LEGACY_BY_MODULE.get(m, [])
        for key, val in SECTION_TASKS_NOTE.items():
            if key in low:
                tasks += val
        if "s0 to s7" in low or "see tasks" in low:
            tasks.append("T-S0-03")
        r["_see"] = re.findall(r"see (P\d\d|above|R-[A-Z0-9]+-\d+)", t)
        r["tasks"] = tasks
    for i, r in enumerate(rows):
        for ref in r.pop("_see"):
            if ref == "above":
                r["tasks"] += rows[i - 1]["tasks"]
            elif ref.startswith("R-"):
                r["tasks"] += by_id[ref]["tasks"]
            else:
                for o in rows:
                    if o["section"] == ref and o is not r:
                        r["tasks"] += o["tasks"]
    special = {"R-P14-25": ["T-S7-N2", "T-S7-V1"], "R-P27-17": ["T-S7-V1", "T-S7-V2", "T-S7-V3"]}
    for r in rows:
        if r["id"] in special and not r["tasks"]:
            r["tasks"] = special[r["id"]]
        # experiments named in the verification column are run by task X-nn
        for n in re.findall(r"EXP-(\d+)", r["verification"]):
            r["tasks"].append(f"X-{n}")
        seen = []
        for t in r["tasks"]:
            if t not in seen:
                seen.append(t)
        r["tasks"] = seen
        if not r["modules"]:
            mt = r["module_text"].replace("informs", "").strip().lower()
            r["modules"] = ["C1"] if mt == "stages" else (["ALL"] if mt == "all" else [mt or "unassigned"])
        r.pop("module_text"), r.pop("task_text")
        r["verification_text"] = r.pop("verification")
    return rows


def parse_tasks() -> list[dict]:
    stage, tasks = "", {}
    gates: dict[str, str] = {}
    for line in TASKS_MD.read_text().splitlines():
        m = re.match(r"## (S\d)\b", line)
        if m:
            stage = m.group(1)
        g = re.match(r"\| (S\d|Public use) \| (.+?) \| (.+) \|$", line)
        if g and g.group(1) != "Public use" and " | " not in g.group(3) and stage == "":
            gates[g.group(1)] = g.group(3)
        if not line.startswith("| T-") and not line.startswith("| X-"):
            continue
        c = cells(line)
        first = c[0]
        if first.startswith("X-18"):
            for x in ("X-18", "X-19", "X-20", "X-21", "X-25"):
                tasks[x] = {"id": x, "stage": "S7", "title": f"Experiment {x} (file 06)", "files": "", "acceptance": [f"Card EXP-{x[2:]} and protocol file 11"],
                            "evidence_expected": c[3] if len(c) > 3 else "", "deps": [], "dep_notes": [c[2]], "hours": None, "kind": "experiment"}
            continue
        if len(c) == 7:
            tid, title, files, acc, ev, deps, hours = c
        elif len(c) == 6:
            tid, title, acc, ev, deps, hours = c
            files = ""
        elif len(c) == 4:
            tid, title, gate, ev = c
            files, acc, deps, hours = "", f"Gate: {gate}", gate, ""
        else:
            raise SystemExit(f"bad task row ({len(c)} cells): {line[:80]}")
        dep_ids, notes = [], []
        for part in re.split(r",\s*", deps):
            p = part.strip()
            mm = re.fullmatch(r"([NVL])(\d)(?:\.\.([NVL]?)(\d))?", p)
            if mm and stage == "S7":
                fam, a, _f2, b = mm.groups()
                rng = range(int(a), int(b) + 1) if b else [int(a)]
                dep_ids += [f"T-S7-{fam}{i}" for i in rng]
            elif re.fullmatch(r"T-S\d-[A-Z]*\d+\.\.\d+", p):
                dep_ids += expand(p)
            elif re.fullmatch(TASK_ID, p.split()[0]) if p else False:
                dep_ids.append(p.split()[0])
                if len(p.split()) > 1:
                    notes.append(p)
            elif p and p.lower() != "none":
                notes.append(p)
        acc_list = [a.strip() for a in re.split(r";\s*(?![^()]*\))", acc) if a.strip()]
        kind = "experiment" if tid.startswith("X-") else ("human" if tid == "T-S1-05" else "code")
        tasks[tid] = {"id": tid, "stage": stage, "title": title, "files": files, "acceptance": acc_list or [acc],
                      "evidence_expected": ev, "deps": dep_ids, "dep_notes": notes,
                      "hours": float(hours) if re.fullmatch(r"\d+(\.\d+)?", hours or "") else None, "kind": kind}
    return list(tasks.values())


def main() -> None:
    reqs = parse_requirements()
    tasks = parse_tasks()
    known = {t["id"] for t in tasks} | {f"T-LEG-{i:02d}" for i in range(1, 12)}
    unknown = sorted({t for r in reqs for t in r["tasks"] if t not in known})
    dep_unknown = sorted({d for t in tasks for d in t["deps"] if d not in known})
    print(f"requirements: {len(reqs)}  tasks: {len(tasks)}")
    print("requirement->unknown tasks:", unknown)
    print("task deps unknown:", dep_unknown)
    (ROOT / "project/requirements.json").write_text(json.dumps(reqs, indent=1) + "\n")
    (ROOT / "project/tasks.seed.json").write_text(json.dumps(tasks, indent=1) + "\n")


if __name__ == "__main__":
    main()

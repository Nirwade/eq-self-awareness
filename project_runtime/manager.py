"""Task manager: the lifecycle, the rules, and the only way a task becomes completed.

Rules enforced here (not by convention):
  * A task is READY only when all its dependencies are COMPLETED and still verified, and its prerequisite
    approvals exist.
  * A task becomes COMPLETED only when every acceptance criterion is covered by fresh, passing evidence that
    was not produced by the task's own assignee, and (if marked) a registered human has approved it.
  * An agent's statement is never evidence. The runner (or a different reviewer) produces evidence.
  * Every task also needs a passing test run and an independent review; UI changes need an independent visual
    check, and their dependents wait for a visual check of the finally synced dashboard (docs/process/
    REVIEW_AND_VERIFICATION.md). Only tasks listed in project/policy.json as finished earlier are exempt.
  * Reviews and confirmations count only for the files, criteria text and reopen count they were given for;
    a review or visual check also lapses when the task's checks are redefined, and a test result counts only
    for the exact check definition that produced it.
  * A file a task has ever named stays under review; leaving COMPLETED is possible only by reopening.
  * A task approval counts only for the exact files, criteria and reopen count it was given for; if they change
    after completion the task is no longer verified until it is reopened and approved again.
  * Three failed attempts escalate to a human (BLOCKED).
  * Every change is appended to tasks.jsonl with who, when and why. Nothing is overwritten.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path

from project_runtime.approvals import ApprovalStore, load_people
from project_runtime.evidence import EvidenceStore, spec_digest
from project_runtime.model import (
    MAX_ATTEMPTS,
    STAGE_ORDER,
    TRANSITIONS,
    AuthorityError,
    EvidenceError,
    Status,
    TransitionError,
)
from project_runtime.store import JsonlLog, TaskStore, now_ms

S = Status

# A change under one of these paths is something a person sees, so someone must look at it.
UI_PATHS = ("project/page", "project_runtime/dashboard.py", "src/eq_ui")
DASHBOARD_CHECKS = "dashboard_checks.jsonl"


class TaskManager:
    def __init__(self, root: Path, clock: Callable[[], int] = now_ms) -> None:
        self.root = Path(root)
        self.clock = clock
        self.store = TaskStore(self.root / "project" / "tasks.jsonl", clock)
        self.evidence = EvidenceStore(self.root, clock)
        self.approvals = ApprovalStore(self.root, clock)

    # ------------------------------------------------------------------ reading
    def all(self) -> dict[str, dict]:
        return self.store.latest()

    def get(self, task_id: str) -> dict:
        tasks = self.all()
        if task_id not in tasks:
            raise KeyError(f"no such task {task_id}")
        return tasks[task_id]

    def people(self) -> dict:
        return load_people(self.root)

    def deps_state(self, task: dict, tasks: dict[str, dict] | None = None, memo: dict[str, str] | None = None) -> list[dict]:
        tasks = tasks or self.all()
        memo = {} if memo is None else memo
        out = [{"id": d, "status": self._dependency_status(tasks[d], tasks, memo) if d in tasks else "missing"}
               for d in task.get("deps", [])]
        stage = task.get("stage")
        if stage in STAGE_ORDER and STAGE_ORDER.index(stage) > 0:
            prev = STAGE_ORDER[STAGE_ORDER.index(stage) - 1]
            before = [x for x in tasks.values() if x.get("stage") == prev]
            open_ = (all(x["status"] in {"completed", "cancelled"} for x in before)  # cheap test first
                     and all(self._dependency_status(x, tasks, memo) in {"completed", "cancelled"} for x in before))
            overridden = self.approvals.is_approved(f"gate-override:{stage}") or self.approvals.is_approved(f"gate-override:{task['id']}")
            out.append({"id": f"gate:{prev}", "status": "completed" if open_ or overridden else "not_started"})
        for scope in task.get("prerequisites", []):
            out.append({"id": f"approval:{scope}", "status": "completed" if self.approvals.is_approved(scope) else "not_started"})
        return out

    def _dependency_status(self, task: dict, tasks: dict[str, dict], memo: dict[str, str]) -> str:
        """"completed" only while the task is still verified, and so is everything it depends on."""
        if task["status"] != S.COMPLETED:
            return task["status"]
        if task["id"] not in memo:
            memo[task["id"]] = "completed_not_verified"  # stands if the dependencies loop back here
            if self.final_check_pending(task):
                memo[task["id"]] = "awaiting_final_check"
            elif self._still_holds(task) and all(
                    d in tasks and self._dependency_status(tasks[d], tasks, memo) in {"completed", "cancelled"}
                    for d in task.get("deps", [])):
                memo[task["id"]] = "completed"
        return memo[task["id"]]

    def _still_holds(self, task: dict) -> bool:
        """An exempt task holds until one of its checks fails; every other task needs everything still in place."""
        if self.exempt(task):
            return all(r is None or r["ok"] for r in self._check_results(task))
        cov = self.coverage(task)
        return (bool(cov) and all(c["covered"] for c in cov) and self.tested(task) and self.review_ok(task)
                and self.visual_ok(task) and self._approval_holds(task))

    def deps_met(self, task: dict, tasks: dict[str, dict] | None = None, memo: dict[str, str] | None = None) -> bool:
        return all(d["status"] == "completed" for d in self.deps_state(task, tasks, memo))

    # ------------------------------------------------------------------ evidence and coverage
    def _current_evidence(self, task: dict) -> list[dict]:
        """Latest evidence per (kind, command, covers, producer); only passing, fresh, independent items."""
        assignee = task.get("assigned_agent")
        defined = None if self.exempt(task) else {spec_digest(s) for s in task.get("checks", [])}
        latest: dict[tuple, dict] = {}
        for e in self.evidence.for_task(task["id"]):
            if e["kind"] == "check" and defined is not None and e.get("context") not in defined:
                continue  # run under a definition the task does not have
            latest[(e["kind"], e["command"], tuple(e["covers"]), e["produced_by"], e.get("context", "") if e["kind"] == "check" else "")] = e
        out = []
        for e in latest.values():
            if not e["ok"] or not self.evidence.is_fresh(e):
                continue
            if assignee and e["produced_by"] == assignee:
                continue  # the assignee cannot vouch for their own work
            out.append(e)
        return out

    def coverage(self, task: dict) -> list[dict]:
        evs = self._current_evidence(task)
        exempt = self.exempt(task)
        files = set() if exempt else set(self._review_inputs(task))
        rows = []
        for i, text in enumerate(task["acceptance"]):
            by = [e for e in evs if i in e["covers"]]
            if not exempt:  # a written confirmation counts only for what was confirmed
                context = self._context(task, text)
                by = [e for e in by if e["kind"] != "review" or (e.get("context") == context and files <= set(e["inputs"]))]
            rows.append({"index": i, "text": text, "covered": bool(by), "by": [e["evidence_id"] for e in by]})
        return rows

    def is_verified(self, task: dict) -> bool:
        cov = self.coverage(task)
        return (task["status"] == S.COMPLETED and bool(cov) and all(c["covered"] for c in cov) and self.tested(task)
                and self.review_ok(task) and self.visual_ok(task) and self._approval_holds(task)
                and not self.final_check_pending(task))

    # ------------------------------------------------------------------ review policy
    def exempt(self, task: dict) -> bool:
        """True only for a task that was already finished when the review policy was adopted and has not been
        reopened since. Every other task is under the full policy."""
        path = self.root / "project" / "policy.json"
        done = json.loads(path.read_text()).get("exempt_completed", {}) if path.exists() else {}
        return task.get("status") == S.COMPLETED and done.get(task["id"]) == task.get("reopened", 0)

    def _check_results(self, task: dict) -> list[dict | None]:
        """The latest runner result of each defined check, or None if that exact definition was never run.
        (Exempt tasks have older results that record only the command.)"""
        old = self.exempt(task)
        latest = {e["command" if old else "context"]: e for e in self.evidence.for_task(task["id"])
                  if e["kind"] == "check" and (old or e.get("context"))}
        return [latest.get(self._command(s) if old else spec_digest(s)) for s in task.get("checks", [])]

    @staticmethod
    def _command(spec: dict) -> str:
        """The command string the runner records for a check."""
        return f"{spec.get('tool')} {' '.join(map(str, spec.get('args', [])))}"

    def tested(self, task: dict) -> bool:
        """A test run by the runner (a written opinion is not a test), and every defined check currently passing."""
        if self.exempt(task):
            return True
        if not all(r and r["ok"] and self.evidence.is_fresh(r) for r in self._check_results(task)):
            return False
        return any(e["kind"] == "check" for e in self._current_evidence(task))

    def needs_code_review(self, task: dict) -> bool:
        """Every task is read by someone who neither did the work nor wrote its tests."""
        return not self.exempt(task)

    def needs_visual(self, task: dict) -> bool:
        if self.exempt(task):
            return False
        ui_paths = [x.casefold() for x in UI_PATHS]
        touched = [p.casefold() for p in self._named_files(task)]  # some disks ignore letter case
        if self._listed_review_files(task):
            # A wide test folder such as "src" no longer means the task changed a screen; a screen path named does.
            touched = [p for p in touched if any(p == u or p.startswith(u + "/") for u in ui_paths)]
            touched += [p.casefold() for p in self._review_inputs(task)]
        return bool(task.get("ui")) or any(p == "." or p == u or p.startswith(u + "/") or u.startswith(p + "/")
                                           for p in touched for u in ui_paths)

    def final_check_pending(self, task: dict) -> bool:
        """A finished UI task is fully verified only once someone has seen the dashboard synced after it finished."""
        if task["status"] != S.COMPLETED or not self.needs_visual(task):
            return False
        log = JsonlLog(self.root / "project" / DASHBOARD_CHECKS)
        seen = [r for r in log.read() if task["id"] in r["completed"]]
        last = seen[-1] if seen else None  # only the last look counts, pass or fail
        return not (last and last["ok"] and last["completed"][task["id"]] == self.final_key(task))

    def final_key(self, task: dict) -> str:
        """What a final dashboard check was about: this completion, the files as they were then, and the review
        and visual check that were current."""
        looks = [(r or {}).get("evidence_id") for r in (self.code_review(task), self.visual_check(task))]
        return f"{task.get('completed_at')}:{self.evidence.inputs_hash(self._review_inputs(task))}:{looks[0]}:{looks[1]}"

    def blockers(self, task: dict) -> dict:
        """What still stands between a task with covered criteria and completion. Empty means nothing."""
        out: dict = {}
        open_deps = [d["id"] for d in self.deps_state(task) if d["status"] != "completed"]
        if open_deps:
            out["deps_open"] = open_deps
        if not self.tested(task):
            out["test_missing"] = True
        if not self.review_ok(task):
            out["review_missing"] = True
        if not self.visual_ok(task):
            out["visual_missing"] = True
        return out

    @staticmethod
    def describe_blockers(blockers: dict) -> str:
        words = {"test_missing": "a passing test run", "review_missing": "a passing independent code review of the current files",
                 "visual_missing": "an independent visual check of the UI change"}
        parts = [words[k] for k in blockers if k in words]
        if "deps_open" in blockers:
            parts.append("dependencies: " + ", ".join(blockers["deps_open"]))
        return "waiting for " + "; ".join(parts)

    def _canonical(self, path: str) -> str:
        """One spelling per file: relative to the project, no "./", "//" or absolute form. "." is the whole project."""
        root = self.root.resolve()
        try:
            full = (root / path).resolve()
        except (OSError, ValueError):
            return path
        return full.relative_to(root).as_posix() if full == root or root in full.parents else path

    def _spec_inputs(self, checks: list[dict]) -> set[str]:
        out: set[str] = set()
        for spec in checks:
            named = spec.get("inputs") or [a for a in map(str, spec.get("args", [])) if (self.root / a).exists() and not a.startswith("-")]
            out |= {self._canonical(str(p)) for p in named}
        return out

    def _check_inputs(self, task: dict) -> set[str]:
        return self._spec_inputs(task.get("checks", []))

    def _artifact_path(self, artifact: str) -> str | None:
        """The artifact as a project-relative path, or None if it is a link, a description or outside the project.
        A path that no longer exists still counts, so deleting a file is a change the review must see."""
        if not artifact or len(artifact) > 1024 or "\n" in artifact or "://" in artifact:
            return None
        try:
            root = self.root.resolve()
            full = (root / artifact).resolve()
            if full == root or root not in full.parents:
                return None
            looks_like_path = not any(c.isspace() for c in artifact) and ("/" in artifact or "." in artifact)
            if not full.exists() and not looks_like_path:
                return None
        except (OSError, ValueError):
            return None
        return str(full.relative_to(root))

    def _task_files(self, task: dict) -> set[str]:
        paths = {self._artifact_path(a) for a in task.get("artifacts", [])} - {None}
        return self._check_inputs(task) | paths

    def _named_files(self, task: dict) -> set[str]:
        """Every file the task names now or has ever named, so redefining checks cannot drop one."""
        out = self._task_files(task)
        for h in self.store.history(task["id"]):
            out |= self._task_files(h)
        return out

    def _listed_review_files(self, task: dict) -> set[str]:
        """Every file ever put on the task's review list (D-105). Empty: the task has no list."""
        out = set(task.get("review_files", []))
        for h in self.store.history(task["id"]):
            out |= set(h.get("review_files", []))
        return out

    def _review_inputs(self, task: dict) -> list[str]:
        """Every file the review is tied to: what the checks read (stated or inferred) and the artifacts that
        are files in the project, now or earlier (an earlier one counts while it exists). A file never named is
        not covered.

        A task with a review list (D-105) is reviewed on that list and its artifact files, not on what its tests
        watch: a file the checks name counts only if it is listed. A file once listed stays while it exists."""
        now = self._task_files(task)
        listed = self._listed_review_files(task)
        if not listed:
            return sorted(now | {p for p in self._named_files(task) - now if (self.root / p).exists()})
        handed_in: set[str] = set()
        for h in [task, *self.store.history(task["id"])]:
            handed_in |= {self._artifact_path(a) for a in h.get("artifacts", [])} - {None}
        current = set(task.get("review_files", []))
        current |= {self._artifact_path(a) for a in task.get("artifacts", [])} - {None}
        current = {p for p in current if not (self.root / p).is_dir()}
        # A screen path named by a check is always covered: the visual check must reopen when the screen changes.
        ui = [x.casefold() for x in UI_PATHS]
        current |= {p for p in self._named_files(task)
                    if any(p.casefold() == u or p.casefold().startswith(u + "/") for u in ui) and (self.root / p).exists()}
        earlier = (listed | handed_in) - current
        return sorted(current | {p for p in earlier if (self.root / p).is_file()})

    def _look_context(self, task: dict) -> str:
        """A review or visual check also covers how the task is tested: redefined checks need a new look."""
        listed = self._listed_review_files(task)
        what = [task["acceptance"], task.get("checks", [])]
        return self._context(task, [*what, sorted(listed)] if listed else what)

    def _context(self, task: dict, what: str | list) -> str:
        """What a review or confirmation was about, besides the files: the criteria text and the reopen count."""
        return hashlib.sha256(json.dumps([what, task.get("reopened", 0)], sort_keys=True).encode()).hexdigest()

    def authors(self, task_id: str) -> set[str]:
        """Everyone who ever held the task, submitted it or wrote its checks. None of them may review it."""
        who: set[str] = set()
        for h in self.store.history(task_id):
            who |= {h.get("assigned_agent"), h.get("checks_defined_by")}
            if h.get("event") in {"started", "submitted", "checks_defined", "artifact_added", "review_files_defined"}:
                who.add(h.get("actor"))
        return who - {None}

    def _latest_look(self, task: dict, command: str) -> dict | None:
        """The latest review or visual check that still applies: the files it covered are unchanged."""
        found = [e for e in self.evidence.for_task(task["id"]) if e["kind"] == "review" and e["command"] == command]
        return found[-1] if found and self.evidence.is_fresh(found[-1]) else None

    def code_review(self, task: dict) -> dict | None:
        return self._latest_look(task, "code-review")

    def visual_check(self, task: dict) -> dict | None:
        return self._latest_look(task, "visual-check")

    def _passes(self, task: dict, record: dict | None) -> bool:
        return bool(record and record["ok"] and record["produced_by"] not in self.authors(task["id"])
                    and record.get("context") == self._look_context(task)
                    and set(self._review_inputs(task)) <= set(record["inputs"]))  # files added later were not looked at

    def review_ok(self, task: dict) -> bool:
        return not self.needs_code_review(task) or self._passes(task, self.code_review(task))

    def visual_ok(self, task: dict) -> bool:
        return not self.needs_visual(task) or self._passes(task, self.visual_check(task))

    def require_independent(self, task_id: str, who: str, what: str) -> None:
        if not (who == "reviewer" or self._is_human(who)):
            raise AuthorityError(f"a {what} comes from the reviewer agent or a human")
        if who in self.authors(task_id):
            raise EvidenceError("the reviewer must not have written the code or its checks")

    def _add_look(self, task_id: str, who: str, ok: bool, report: str, command: str, name: str, note: str) -> dict:
        t = self.get(task_id)
        if not report.strip():
            raise EvidenceError("a review needs a written report")
        inputs = self._review_inputs(t)
        if not inputs:
            raise EvidenceError("define the task's checks first, so the review is tied to the files it covers")
        missing = sorted(p for p in self._check_inputs(t) if not (self.root / p).exists())
        if missing:
            raise EvidenceError("check inputs do not exist: " + ", ".join(missing))
        other = [a[:120] for a in t.get("artifacts", []) if self._artifact_path(a) is None]
        note += "; not covered (not project files): " + "; ".join(other) if other else ""
        return self.evidence.add(task_id, kind="review", produced_by=who, ok=ok, name=name, data=report,
                                 inputs=inputs, command=command, note=note, context=self._look_context(t))

    def add_code_review(self, task_id: str, reviewer: str, ok: bool, report: str, serious: int = 0) -> dict:
        """Record a review. A pass needs zero open serious findings; after a rejection the files must have changed."""
        self.require_independent(task_id, reviewer, "code review")
        if serious < 0:
            raise ValueError("serious findings cannot be negative")
        if ok and serious:
            raise EvidenceError(f"a review with {serious} open serious finding(s) cannot pass: fix them, then review again")
        if ok:  # changing the file list is not a fix: the files that were rejected must themselves have changed
            for e in self.evidence.for_task(task_id):
                if e["command"] == "code-review" and not e["ok"] and self.evidence.inputs_hash(e["inputs"]) == e["inputs_hash"]:
                    raise EvidenceError(f"the files are unchanged since the rejection {e['evidence_id']}: fix the findings first")
        return self._add_look(task_id, reviewer, ok, report, "code-review", "code-review.md",
                              f"independent code review; open serious findings: {serious}")

    def add_visual_check(self, task_id: str, reviewer: str, ok: bool, report: str) -> dict:
        """Record that someone independent looked at the UI change and what they saw."""
        self.require_independent(task_id, reviewer, "visual check")
        return self._add_look(task_id, reviewer, ok, report, "visual-check", "visual-check.md", "independent visual check")

    # ------------------------------------------------------------------ approvals
    def approval_digest(self, task: dict) -> str:
        """What a task approval is given for: its criteria, its files as they are now, and its reopen count."""
        inputs = self._review_inputs(task)
        what = [task["acceptance"], inputs, self.evidence.inputs_hash(inputs), sorted(task.get("artifacts", [])), task.get("reopened", 0)]
        return hashlib.sha256(json.dumps(what).encode()).hexdigest()

    def _approval_holds(self, task: dict) -> bool:
        """A finished task that needed an approval keeps counting only while that approval still matches it."""
        return self.exempt(task) or not task.get("approval_required") or self.approval_ok(task)

    def approval_ok(self, task: dict) -> bool:
        last = self.approvals.latest(f"task:{task['id']}")
        return bool(last and last["decision"] == "approved" and last.get("snapshot") == self.approval_digest(task))

    def add_dependency(self, task_id: str, dep: str, actor: str, reason: str) -> dict:
        """Make a task wait for another one. Recorded with a reason."""
        t = self.get(task_id)
        if not self._is_known(actor):
            raise AuthorityError(f"{actor!r} is not a registered agent or human")
        if not reason:
            raise ValueError("a reason is required")
        tasks = self.all()
        if dep not in tasks:
            raise KeyError(f"no such task {dep}")
        stages = (tasks[dep].get("stage"), t.get("stage"))
        if all(s in STAGE_ORDER for s in stages) and STAGE_ORDER.index(stages[0]) > STAGE_ORDER.index(stages[1]):
            raise ValueError(f"{task_id} cannot wait for a task in a later stage: it would never be released")
        seen, queue = set(), [dep]
        while queue:
            cur = queue.pop()
            if cur == task_id:
                raise ValueError(f"{task_id} -> {dep} would make a cycle")
            if cur not in seen and cur in tasks:
                seen.add(cur)
                queue.extend(tasks[cur].get("deps", []))
        if t["status"] not in {S.NOT_STARTED, S.READY}:
            raise TransitionError(f"{task_id}: dependencies can only change before the task starts")
        self.store.put({**t, "deps": sorted(set(t.get("deps", [])) | {dep})}, event="dependency_added", actor=actor,
                       note=f"{dep}: {reason}")
        self.refresh()
        return self.get(task_id)

    # ------------------------------------------------------------------ helpers
    def _next_action(self, t: dict) -> str:
        st = Status(t["status"])
        if st == S.NOT_STARTED:
            waiting = [d["id"] for d in self.deps_state(t) if d["status"] != "completed"]
            return "Waiting for: " + ", ".join(waiting) if waiting else "Release to ready"
        if st == S.READY:
            return f"Start (owner role: {t.get('owner_role', 'unassigned')})"
        if st == S.IN_PROGRESS:
            return f"{t.get('assigned_agent')} to finish and submit for verification"
        if st == S.AWAITING_VERIFICATION:
            return "Run checks; every criterion needs independent passing evidence, a test run and an independent review"
        if st == S.AWAITING_APPROVAL:
            return "Waiting for a human approval (Shashi)"
        if st == S.FAILED:
            return f"Retry (attempt {t.get('attempts', 0)} of {MAX_ATTEMPTS}) or escalate"
        if st == S.BLOCKED:
            return "Human decision needed: " + (t.get("blocked_reason") or "escalated")
        if st == S.COMPLETED:
            return "None (verified)"
        return "None (cancelled)"

    def _move(self, task: dict, new: Status, actor: str, event: str, note: str = "", **changes) -> dict:
        cur = Status(task["status"])
        if new not in TRANSITIONS[cur] or (cur == S.COMPLETED and event != "reopened"):
            raise TransitionError(f"{task['id']}: {cur.value} -> {new.value} is not allowed")
        t = dict(task)
        t.update(changes)
        t["status"] = new.value
        t["next_action"] = ""
        t["next_action"] = self._next_action(t)
        return self.store.put(t, event=event, actor=actor, note=note)

    def _is_human(self, who: str) -> bool:
        return who in self.people().get("humans", [])

    def _is_known(self, who: str) -> bool:
        p = self.people()
        return who in p.get("humans", []) or who in p.get("agents", [])

    # ------------------------------------------------------------------ creation
    def create(self, task: dict, actor: str) -> dict:
        if task["id"] in self.all():
            raise ValueError(f"{task['id']} already exists")
        t = {"status": S.NOT_STARTED.value, "attempts": 0, "assigned_agent": None, "artifacts": [], "checks": [],
             "deps": [], "dep_notes": [], "prerequisites": [], "requirements": [], "approval_required": False,
             "legacy": False, "escalated": False, "reopened": 0, "blocked_reason": "", "kind": "code",
             "owner_role": "developer", "files": "", "evidence_expected": "", "hours": None, **task}
        t["next_action"] = self._next_action(t)
        return self.store.put(t, event="created", actor=actor)

    def refresh(self, actor: str = "system") -> list[str]:
        """Release tasks whose dependencies are complete (not_started -> ready)."""
        tasks = self.all()
        released = []
        memo: dict[str, str] = {}
        for t in tasks.values():
            if t["status"] not in {S.NOT_STARTED, S.READY}:
                continue
            met = self.deps_met(t, tasks, memo)
            if t["status"] == S.NOT_STARTED and met:
                self._move(t, S.READY, actor, "released", "dependencies and stage gate satisfied")
                released.append(t["id"])
            elif t["status"] == S.READY and not met:
                waiting = [d["id"] for d in self.deps_state(t, tasks, memo) if d["status"] != "completed"]
                self._move(t, S.NOT_STARTED, actor, "held", "not ready: " + ", ".join(waiting))
        return released

    # ------------------------------------------------------------------ lifecycle
    def set_checks(self, task_id: str, checks: list[dict], actor: str) -> dict:
        t = self.get(task_id)
        if not self._is_known(actor):
            raise AuthorityError(f"{actor!r} is not a registered agent or human")
        if t["status"] in {S.COMPLETED, S.CANCELLED}:
            raise TransitionError(f"{task_id} is {t['status']}: reopen it before changing its checks")
        root = self.root.resolve()
        for path in sorted(self._spec_inputs(checks)):
            full = (root / path).resolve()
            if full != root and root not in full.parents:
                raise EvidenceError(f"check input is outside the project: {path}")
        return self.store.put({**t, "checks": checks, "checks_defined_by": actor}, event="checks_defined", actor=actor,
                              note=f"{len(checks)} check(s) defined by {actor}")

    def set_review_files(self, task_id: str, files: list[str], actor: str) -> dict:
        """Name the files a task's review, visual check and approval are about (D-105): the code it changed, its
        own tests and the documents it produced. Files only. Tests keep watching what the checks name. Whoever
        names them cannot review the task, and a changed list needs a new look."""
        t = self.get(task_id)
        if not self._is_known(actor):
            raise AuthorityError(f"{actor!r} is not a registered agent or human")
        if t["status"] == S.CANCELLED:
            raise TransitionError(f"{task_id} is cancelled")
        if not isinstance(files, list) or not files or not all(isinstance(f, str) and f.strip() for f in files):
            raise EvidenceError("a review list is a non-empty list of file paths")
        root = self.root.resolve()
        names = set()
        for f in files:
            full = (root / f).resolve()
            if root not in full.parents or not full.is_file():
                raise EvidenceError(f"a review list holds existing files of the project, not folders: {f}")
            names.add(str(full.relative_to(root)))
        return self.store.put({**t, "review_files": sorted(names)}, event="review_files_defined", actor=actor,
                              note=f"{len(names)} review file(s) named by {actor}")

    def amend_acceptance(self, task_id: str, acceptance: list[str], actor: str, reason: str) -> dict:
        """Change a task's acceptance criteria. Always recorded with a reason; only allowed before the task completes."""
        t = self.get(task_id)
        if not reason:
            raise ValueError("a reason is required")
        if t["status"] == S.COMPLETED:
            raise TransitionError("reopen the task before changing its criteria")
        return self.store.put({**t, "acceptance": acceptance, "acceptance_before": t["acceptance"]}, event="acceptance_amended",
                              actor=actor, note=reason)

    def start(self, task_id: str, agent: str) -> dict:
        if not self._is_known(agent):
            raise AuthorityError(f"{agent!r} is not a registered agent or human")
        self.refresh()
        t = self.get(task_id)
        if not self.deps_met(t):
            waiting = [d["id"] for d in self.deps_state(t) if d["status"] != "completed"]
            raise TransitionError(f"{task_id}: dependencies not complete: {', '.join(waiting)}")
        if t["status"] == S.FAILED:
            raise TransitionError(f"{task_id}: retry it first")
        return self._move(t, S.IN_PROGRESS, agent, "started", assigned_agent=agent)

    def submit(self, task_id: str, agent: str, artifacts: list[str] | None = None, note: str = "") -> dict:
        t = self.get(task_id)
        if agent != t.get("assigned_agent") and not self._is_human(agent):
            raise AuthorityError(f"only {t.get('assigned_agent')} (or a human) can submit {task_id}")
        return self._move(t, S.AWAITING_VERIFICATION, agent, "submitted", note,
                          artifacts=sorted(set(t.get("artifacts", [])) | set(artifacts or [])))

    def verify(self, task_id: str, actor: str, *, run_checks: bool = True) -> dict:
        """Run the task's checks, then complete it only if every criterion is covered. Returns a report."""
        t = self.get(task_id)
        if t["status"] != S.AWAITING_VERIFICATION:
            raise TransitionError(f"{task_id}: must be awaiting_verification, is {t['status']}")
        failed = []
        if run_checks:
            for spec in t.get("checks", []):
                rec = self.evidence.run_check(task_id, spec)
                if not rec["ok"]:
                    failed.append(rec["evidence_id"])
        cov = self.coverage(t)
        uncovered = [c for c in cov if not c["covered"]]
        report = {"task": task_id, "coverage": cov, "failed_evidence": failed, "completed": False, "status": t["status"]}
        if failed:
            moved = self.fail(task_id, actor, f"check failed: {', '.join(failed)}")
            report["status"] = moved["status"]
            return report
        if uncovered:
            self.store.put({**t}, event="verify_incomplete", actor=actor,
                           note="uncovered criteria: " + "; ".join(str(c["index"]) for c in uncovered))
            return report
        blockers = self.blockers(t)
        if blockers:
            report.update(blockers)
            self.store.put({**t}, event="verify_incomplete", actor=actor, note=self.describe_blockers(blockers))
            return report
        if t.get("approval_required") and not self.approval_ok(t):
            moved = self._move(t, S.AWAITING_APPROVAL, actor, "verified", "all criteria covered; waiting for approval",
                               verified_by=sorted({e for c in cov for e in c["by"]}))
            report["status"] = moved["status"]
            return report
        moved = self._move(t, S.COMPLETED, actor, "completed", "all criteria covered by independent evidence",
                           verified_by=sorted({e for c in cov for e in c["by"]}), completed_at=self.clock())
        report.update(completed=True, status=moved["status"])
        return report

    def recheck(self, task_id: str, actor: str) -> dict:
        """Re-run the checks of a completed task (e.g. after its inputs changed). The status does not change;
        the dashboard shows the task as verified only while fresh passing evidence exists."""
        t = self.get(task_id)
        for spec in t.get("checks", []):
            self.evidence.run_check(task_id, spec)
        cov = self.coverage(t)
        self.store.put({**t}, event="rechecked", actor=actor, note="all criteria covered" if all(c["covered"] for c in cov) else "criteria NOT covered")
        return {"task": task_id, "coverage": cov}

    def add_review(self, task_id: str, reviewer: str, criterion: int, ok: bool, note: str) -> dict:
        t = self.get(task_id)
        if reviewer == t.get("assigned_agent"):
            raise EvidenceError("the assignee cannot review their own task")
        if not self._is_known(reviewer):
            raise AuthorityError(f"{reviewer!r} is not registered")
        if not 0 <= criterion < len(t["acceptance"]):
            raise EvidenceError("no such criterion")
        return self.evidence.add(task_id, kind="review", produced_by=reviewer, ok=ok, name=f"review-{criterion}.txt",
                                 data=f"reviewer: {reviewer}\ncriterion {criterion}: {t['acceptance'][criterion]}\nresult: {'ok' if ok else 'not ok'}\n\n{note}\n",
                                 covers=[criterion], note=note, inputs=self._review_inputs(t),
                                 context=self._context(t, t["acceptance"][criterion]))

    def approve(self, task_id: str, approver: str, note: str = "", source: str = "chat") -> dict:
        t = self.get(task_id)
        if t["status"] != S.AWAITING_APPROVAL:
            raise TransitionError(f"{task_id}: not awaiting approval")
        # check first: an approval that cannot be used must not stay on record and count later
        if not all(c["covered"] for c in self.coverage(t)):
            raise EvidenceError("criteria are no longer covered by fresh evidence; re-verify first")
        blockers = self.blockers(t)
        if blockers:
            raise EvidenceError("cannot approve yet: " + self.describe_blockers(blockers))
        if not self._is_human(approver):
            raise AuthorityError(f"only a registered human can approve, not {approver!r}")
        self.approvals.record(f"task:{task_id}", approver, "approved", note=note, source=source, snapshot=self.approval_digest(t))
        return self._move(t, S.COMPLETED, approver, "approved", note, completed_at=self.clock())

    def request_changes(self, task_id: str, approver: str, note: str, source: str = "chat") -> dict:
        t = self.get(task_id)
        if t["status"] not in {S.AWAITING_VERIFICATION, S.AWAITING_APPROVAL}:
            raise TransitionError(f"{task_id}: only work submitted for verification or approval can be sent back")
        self.approvals.record(f"task:{task_id}", approver, "changes_requested", note=note, source=source)
        return self._move(t, S.IN_PROGRESS, approver, "changes_requested", note)

    def fail(self, task_id: str, actor: str, reason: str) -> dict:
        t = self.get(task_id)
        attempts = t.get("attempts", 0) + 1
        failed = self._move(t, S.FAILED, actor, "failed", reason, attempts=attempts)
        if attempts >= MAX_ATTEMPTS:
            return self._move(failed, S.BLOCKED, "system", "escalated", f"{attempts} failed attempts",
                              escalated=True, blocked_reason=f"{attempts} failed attempts: {reason}")
        return failed

    def retry(self, task_id: str, actor: str) -> dict:
        return self._move(self.get(task_id), S.READY, actor, "retry")

    def block(self, task_id: str, actor: str, reason: str) -> dict:
        return self._move(self.get(task_id), S.BLOCKED, actor, "blocked", reason, blocked_reason=reason)

    def unblock(self, task_id: str, actor: str) -> dict:
        t = self.get(task_id)
        if t.get("escalated") and not self._is_human(actor):
            raise AuthorityError("an escalated task can only be released by a human")
        return self._move(t, S.READY, actor, "unblocked", escalated=False, blocked_reason="")

    def cancel(self, task_id: str, actor: str, reason: str) -> dict:
        if not reason:
            raise ValueError("a reason is required")
        return self._move(self.get(task_id), S.CANCELLED, actor, "cancelled", reason)

    def reopen(self, task_id: str, actor: str, reason: str) -> dict:
        if not reason:
            raise ValueError("a reason is required")
        t = self.get(task_id)
        return self._move(t, S.IN_PROGRESS, actor, "reopened", reason, reopened=t.get("reopened", 0) + 1, verified_by=[])

    def note(self, task_id: str, actor: str, text: str, source: str = "chat") -> dict:
        t = self.get(task_id)
        return self.store.put({**t}, event="note", actor=actor, note=f"[{source}] {text}")

    def sync_requirements(self, actor: str = "system") -> list[str]:
        """Re-link tasks to the requirements that cite them (after the register changes). Appends events only."""
        reqs = json.loads((self.root / "project" / "requirements.json").read_text())
        by_task: dict[str, list[str]] = {}
        for r in reqs:
            for t in r["tasks"]:
                by_task.setdefault(t, []).append(r["id"])
        changed = []
        for t in self.all().values():
            if t.get("created_by"):
                continue  # created on the board: its own requirement links are authoritative
            new = by_task.get(t["id"], [])
            if new != t.get("requirements", []):
                self.store.put({**t, "requirements": new}, event="requirements_synced", actor=actor, note=f"{len(new)} requirement(s)")
                changed.append(t["id"])
        return changed

    # ------------------------------------------------------------------ seeding
    def init_from_seed(self, actor: str = "system") -> int:
        if self.all():
            raise ValueError("tasks.jsonl already has tasks; refusing to re-seed")
        seed = json.loads((self.root / "project" / "tasks.seed.json").read_text())
        reqs = json.loads((self.root / "project" / "requirements.json").read_text())
        by_task: dict[str, list[str]] = {}
        for r in reqs:
            for t in r["tasks"]:
                by_task.setdefault(t, []).append(r["id"])
        from project_runtime.legacy import LEGACY_TASKS
        for t in seed + LEGACY_TASKS:
            t = dict(t)
            t["requirements"] = by_task.get(t["id"], [])
            if t["id"].startswith("T-LEG"):
                t["legacy"] = True
            t["owner_role"] = ("researcher" if t["id"].startswith("X-") else
                               "human reviewer" if t["id"] in {"T-S1-05"} else
                               "docs" if t["id"] in {"T-S0-02", "T-S0-10", "T-S0-11", "T-S0-12"} else "developer")
            t["approval_required"] = "approval" in t.get("evidence_expected", "").lower() or t["id"] in {"T-S7-N4", "T-S7-RD"}
            if any("design approved" in n for n in t.get("dep_notes", [])):
                t["prerequisites"] = ["design-pack"]
            self.create(t, actor)
        return len(seed) + len(LEGACY_TASKS)

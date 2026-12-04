"""Evidence store: files plus an index, and a runner that produces evidence itself.

Evidence is what counts. An agent's statement that work is done is not evidence. The runner executes a
check (tests, lint, a script) with no shell, saves the full output, hashes it, and records the exit code.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from project_runtime.model import EvidenceError
from project_runtime.store import JsonlLog, now_ms

TOOLS = {"pytest", "ruff", "script"}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def spec_digest(spec: dict) -> str:
    """Identifies one exact check definition, so a result counts only for the definition that produced it."""
    return sha256_bytes(json.dumps(spec, sort_keys=True).encode())


class EvidenceStore:
    def __init__(self, root: Path, clock: Callable[[], int] = now_ms) -> None:
        self.root = Path(root)
        self.dir = self.root / "project" / "evidence"
        self.index = JsonlLog(self.dir / "index.jsonl")
        self.clock = clock

    # ---- hashing of the files a check depends on (to detect stale evidence)
    def inputs_hash(self, paths: list[str]) -> str:
        h = hashlib.sha256()
        for rel in sorted(set(paths)):
            p = self.root / rel
            files = sorted(q for q in p.rglob("*") if q.is_file() and "__pycache__" not in q.parts and q.suffix != ".pyc"
                           and q.name != ".DS_Store") if p.is_dir() else [p]
            for f in files:
                h.update(str(f.relative_to(self.root)).encode())
                h.update(sha256_bytes(f.read_bytes()).encode() if f.exists() else b"MISSING")
        return h.hexdigest()

    def _next_id(self) -> str:
        return f"EV-{len(self.index.read()) + 1:06d}"

    def add(self, task_id: str, *, kind: str, produced_by: str, ok: bool, name: str, data: bytes | str,
            covers: list[int] | None = None, inputs: list[str] | None = None, command: str = "",
            exit_code: int | None = None, duration_s: float | None = None, note: str = "", context: str = "") -> dict:
        if kind not in {"check", "review", "result", "decision", "approval"}:
            raise EvidenceError(f"unknown evidence kind {kind!r}")
        raw = data.encode() if isinstance(data, str) else data
        folder = self.dir / task_id
        folder.mkdir(parents=True, exist_ok=True)
        ev_id = self._next_id()
        rel = f"project/evidence/{task_id}/{ev_id}-{name}"
        (self.root / rel).write_bytes(raw)
        rec = {
            "evidence_id": ev_id, "task_id": task_id, "kind": kind, "produced_by": produced_by, "ok": bool(ok),
            "path": rel, "sha256": sha256_bytes(raw), "covers": covers or [], "inputs": inputs or [],
            "inputs_hash": self.inputs_hash(inputs or []) if inputs else "", "command": command,
            "exit_code": exit_code, "duration_s": duration_s, "note": note, "context": context, "at": self.clock(),
        }
        self.index.append(rec)
        return rec

    def for_task(self, task_id: str) -> list[dict]:
        return [r for r in self.index.read() if r["task_id"] == task_id]

    def is_intact(self, rec: dict) -> bool:
        p = self.root / rec["path"]
        return p.exists() and sha256_bytes(p.read_bytes()) == rec["sha256"]

    def is_fresh(self, rec: dict) -> bool:
        """True if the files the check depends on are unchanged since the check ran, and the output file is intact."""
        if not self.is_intact(rec):
            return False
        if rec.get("inputs"):
            return self.inputs_hash(rec["inputs"]) == rec["inputs_hash"]
        return True

    def run_check(self, task_id: str, spec: dict, *, timeout: int = 1800) -> dict:
        tool = spec.get("tool")
        if tool not in TOOLS:
            raise EvidenceError(f"check tool must be one of {sorted(TOOLS)}")
        args = [str(a) for a in spec.get("args", [])]
        if tool == "pytest":
            argv = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args]
        elif tool == "ruff":
            argv = [sys.executable, "-m", "ruff", *args]
        else:
            script = (self.root / args[0]).resolve() if args else None
            if script is None or self.root.resolve() not in script.parents:
                raise EvidenceError("script checks must be a file inside the project")
            argv = [sys.executable, *args]
        t0 = time.perf_counter()
        proc = subprocess.run(argv, cwd=self.root, capture_output=True, text=True, timeout=timeout, check=False)
        dur = time.perf_counter() - t0
        text = f"$ {tool} {' '.join(args)}\n(exit {proc.returncode}, {dur:.1f}s)\n\n{proc.stdout}{proc.stderr}"
        inputs = spec.get("inputs") or [a for a in args if (self.root / a).exists() and not a.startswith("-")]
        ok = proc.returncode == 0
        if ok and spec.get("no_skips") and re.search(r"\b\d+ skipped\b", proc.stdout + proc.stderr):
            ok = False
            text += "\nNOT OK: some tests were skipped and this check does not accept skips.\n"
        return self.add(task_id, kind="check", produced_by=f"runner:{tool}", ok=ok,
                        name=f"{tool}.txt", data=text, covers=spec.get("covers", []), inputs=inputs,
                        command=f"{tool} {' '.join(args)}", exit_code=proc.returncode, duration_s=round(dur, 2),
                        context=spec_digest(spec))

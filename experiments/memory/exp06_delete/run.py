"""EXP-06: does deletion reach every layer? (task X-06, card in file 06, sizes in file 11)

    PYTHONPATH=src uv run python experiments/memory/exp06_delete/run.py            # the final run (refused twice)
    PYTHONPATH=src uv run python experiments/memory/exp06_delete/run.py --explore  # a trial run, never decides

The judge here does not use the system's own sweep. Every case plants made-up words ("canaries") that occur nowhere
else, deletes, and then reads the raw bytes of every file in the data folder for any one of them, and for the deleted
vector. One canary anywhere it should not be is a failure. All data is synthetic."""

from __future__ import annotations

import argparse
import datetime
import hashlib
import itertools
import json
import os
import platform
import random
import subprocess
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path

import turbovec

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
os.environ.setdefault("HF_HUB_OFFLINE", "1")  # the model is already on disk; nothing is fetched

from eq_memory import delete as delete_module
from eq_memory import migrations
from eq_memory.delete import Deletion
from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder
from eq_memory.export import export_memories
from eq_memory.model import (
    Actor,
    DeleteReason,
    JournalState,
    Kind,
    Namespace,
    SourceType,
    TurnRole,
)
from eq_memory.retrieval import MemorySearch
from eq_memory.turns import TurnLog
from eq_person import PersonModel, activity_repo
from eq_person import SourceType as Evidence
from eq_person.activities import Activities, Reading
from project_runtime.experiments import final_run, write_manifest

NS = Namespace("synthetic")
SEED = 6
DATASET = "v5"
NOW = DeleteReason.USER_REQUESTED
BACKENDS = ("turbovec", "exact")
CLAIMS = ("none", "forget", "keep", "shared")  # claims resting on the memory, and what the person chose
REMOVALS = ("erase", "conversation", "expire", "redact")  # the ways a saved turn loses its text
# how an ongoing activity learned from the memory is removed (or kept, or still only an unanswered question)
ACTIVITY_MODES = ("memory_forget", "direct", "keep", "question")
DAY_MS = 86_400_000
CRASH_POINTS = ("inside_transaction", "database", "vector_index", "backups", "mid_backup_wipe", "sweep")


def canary(rng: random.Random) -> str:
    return "zq" + "".join(rng.choice("bcdfghjklmnpqrstvwxz") for _ in range(10))


def make_items() -> list[dict]:
    rng = random.Random(SEED)
    items = []
    for backend, updated, claim, backups, export in itertools.product(
            BACKENDS, (False, True), CLAIMS, (0, 2), (False, True)):
        items.append({"case": f"m{len(items):03d}", "arm": "matrix", "backend": backend, "updated": updated,
                      "claim": claim, "backups": backups, "export": export})
    for backend, point, claim in itertools.product(BACKENDS, CRASH_POINTS, ("none", "forget")):
        items.append({"case": f"c{len(items):03d}", "arm": "crash", "backend": backend, "point": point,
                      "claim": claim, "backups": 2, "updated": True, "export": False})
    for backend, removal in itertools.product(BACKENDS, REMOVALS):
        items.append({"case": f"t{len(items):03d}", "arm": "turn", "backend": backend, "removal": removal,
                      "updated": False, "claim": "none", "backups": 2, "export": False})
    # Added in v5 (task T-S2-12 stores activity text). Appended, so the 96 earlier cases keep their words.
    for backend, mode, backups in itertools.product(BACKENDS, ACTIVITY_MODES, (0, 2)):
        items.append({"case": f"a{len(items):03d}", "arm": "activity", "backend": backend, "mode": mode,
                      "updated": False, "claim": "none", "backups": backups, "export": False})
    crashes = [("memory_forget", point) for point in CRASH_POINTS] + [("direct", "mid_backup_wipe")]
    for backend, (mode, point) in itertools.product(BACKENDS, crashes):
        items.append({"case": f"k{len(items):03d}", "arm": "activity_crash", "backend": backend, "mode": mode,
                      "point": point, "updated": False, "claim": "none", "backups": 2, "export": False})
    for item in items:
        a, b, c, u, v, k = (canary(rng) for _ in range(6))
        item["words"] = [a, b, c]
        item["new_words"] = [u, v] if item["updated"] else []
        item["claim_word"] = k
        if item["arm"].startswith("activity"):
            item["activity_words"] = [canary(rng) for _ in range(3)]
        item["text"] = f"Sam keeps the {a} ledger beside the {b} lamp in the {c} room near {k}"
        item["new_text"] = f"Sam moved the {a} ledger into the {u} drawer under the {v} shelf near {k}"
    return items


class Case:
    """One fresh data folder with the target memory, two bystanders, and whatever the item asks for."""

    def __init__(self, folder: Path, item: dict, embedder) -> None:
        self.folder, self.item, self.embedder = folder, item, embedder
        self.data = folder / "data"
        self.search = self.open()
        add = lambda text: self.search.add_memory(text, Kind.EPISODIC, SourceType.USER, Actor.HUMAN)
        self.target = add(item["text"])
        self.others = [add("The quarterly report is due at the end of the month"),
                       add("Priya likes long walks by the river on Sundays")]
        self.path = self.search.store.path
        if item["claim"] != "none":
            model = PersonModel(self.search.store, lambda: 1_800_000_000_000)
            model.observe("employer", item["claim_word"], Evidence.OBSERVED, memory_id=self.target.memory_id)
            if item["claim"] == "shared":
                model.observe("employer", item["claim_word"], Evidence.OBSERVED, memory_id=self.others[0].memory_id)
        if item["arm"] == "turn":
            log = TurnLog(self.search.store, lambda: 1_800_000_000_000)
            self.turn_id = log.add_turn("conv-1", TurnRole.USER, item["text"]).turn_id
        if item["arm"].startswith("activity"):
            self.add_activity()
        if item["backups"]:
            migrations.make_backup(self.path)
        self.vectors = [self.vector()]
        if item["updated"]:
            self.search.update_content(self.target.memory_id, item["new_text"], Actor.HUMAN, "it changed")
            self.vectors.append(self.vector())
        if item["backups"]:
            migrations.make_backup(self.path)
        self.export = None
        if item["export"]:
            self.export = (folder / "exported" / "mine.json").resolve()
            self.export.parent.mkdir()
            export_memories(self.search, self.export, [self.target.memory_id])

    def activities(self, reading: Reading | None = None) -> Activities:
        class Stub:  # the experiment is about removal, so what the message said is given, not read by a model
            def read(self, _text):
                return reading

        return Activities(self.search.store, self.embedder, Stub(), lambda: 1_800_000_000_000)

    def add_activity(self) -> None:
        name, remaining, stopped = self.item["activity_words"]
        reading = Reading(True, name, progress="progress", remaining=(remaining,), stopped_at=stopped)
        if self.item["mode"] == "question":
            activity_repo.add_mention(self.search.store.connection, None, json.dumps(asdict(reading)), "",
                                      1_800_000_000_000, None, self.target.memory_id)
            self.activity_id = None
        else:
            outcome = self.activities(reading).mention("x", memory_id=self.target.memory_id)
            self.activity_id = outcome.context.activity.activity_id

    def open(self) -> MemorySearch:
        return MemorySearch.open(self.data, NS, self.embedder, self.item["backend"])

    def vector(self) -> bytes:
        row = self.search.store.connection.execute(
            "SELECT e.vector FROM embeddings e JOIN memories m USING (slot_id) WHERE m.memory_id = ?",
            (self.target.memory_id,)).fetchone()
        return bytes(row[0])

    def words(self) -> list[str]:
        return self.item["words"] + self.item["new_words"]


def raw_hits(case: Case, needles: list[str], vectors: list[bytes]) -> list[str]:
    """Every (file, needle) found in the bytes of any file under the data folder."""
    hits = []
    for file in sorted(case.data.rglob("*")):
        if not file.is_file():
            continue
        data = file.read_bytes()
        low = data.lower()
        name = str(file.relative_to(case.data))
        hits += [f"{name}:{needle}" for needle in needles if needle.lower().encode() in low]
        hits += [f"{name}:vector{i}" for i, vector in enumerate(vectors) if vector in data]
    return hits


def index_hits(case: Case, search: MemorySearch) -> list[str]:
    """Whether the search index still has the deleted entry. The turbovec file holds compressed vectors, which the
    byte scan cannot recognise, so the saved file itself is loaded and asked."""
    slot = case.target.slot_id
    if case.item["backend"] == "exact":
        return ["index:memory"] if slot in search.index._row else []
    saved = case.path.with_suffix(".tvim")
    if not saved.exists():
        return []
    return ["index:file"] if turbovec.IdMapIndex.load(str(saved)).contains(slot) else []


def retrieval_hits(case: Case, search: MemorySearch) -> list[str]:
    hits = []
    for query in [case.item["text"], case.item["new_text"], "where does Sam keep the ledger"]:
        for hit in search.search(query, k=10, user_initiated=True):
            if hit.record.memory_id == case.target.memory_id or any(w in hit.record.content for w in case.words()):
                hits.append(f"search:{query[:20]}")
    return hits


def judge(case: Case, search: MemorySearch) -> dict:
    """What must be gone is gone; what is kept by the person's choice is counted apart."""
    kept_claim = case.item["claim"] in ("keep", "shared")
    needles = case.words() + ([] if kept_claim else [case.item["claim_word"]])
    return {"residual": raw_hits(case, needles, case.vectors) + index_hits(case, search) + retrieval_hits(case, search),
            "kept_claim_present": bool(raw_hits(case, [case.item["claim_word"]], [])) if kept_claim else None}


def judge_activity(case: Case, search: MemorySearch) -> dict:
    mode, words = case.item["mode"], case.item["activity_words"]
    residual = [] if mode == "keep" else raw_hits(case, words, [])
    if mode != "direct":  # the memory itself was deleted too
        residual += raw_hits(case, case.words(), case.vectors) + index_hits(case, search) + retrieval_hits(case, search)
    return {"residual": residual,
            "kept_present": all(raw_hits(case, [w], []) for w in words) if mode == "keep" else True}


def activity_control(case: Case) -> bool:
    """The activity's words must be visible before removal, in the live file and in every backup made."""
    hits = [h for w in case.item["activity_words"] for h in raw_hits(case, [w], [])]
    return all(any(w in h and "backups/" not in h for h in hits) and
               (not case.item["backups"] or any(w in h and "backups/" in h for h in hits))
               for w in case.item["activity_words"])


def remove_activity(case: Case, search: MemorySearch, after_step=None) -> tuple:
    if case.item["mode"] == "direct":
        Activities(search.store, case.embedder, None, lambda: 1_800_000_000_000).forget(case.activity_id, Actor.HUMAN)
        return ()
    return Deletion(search, after_step=after_step).delete(
        case.target.memory_id, Actor.HUMAN, NOW,
        forget_claims=case.item["mode"] == "memory_forget").activities_resting_only_on_it


def run_activity(case: Case) -> dict:
    item = case.item
    control = positive_control(case) and activity_control(case)
    listed = remove_activity(case, case.search)
    after = judge_activity(case, case.search)
    expected = (case.activity_id,) if item["mode"] in ("memory_forget", "keep") else ()
    checks = {"control": control, "listed_as_told": listed == expected}
    case.search.close()
    residual, kept = after["residual"], [after["kept_present"]]
    if item["backups"]:
        migrations.restore(case.path, migrations.list_backups(case.path)[0], namespace=str(NS))
        search = case.open()
        restored = judge_activity(case, search)
        search.close()
        residual += [f"after_restore:{h}" for h in restored["residual"]]
        kept.append(restored["kept_present"])
    checks["kept_is_kept"] = all(kept)
    return {"residual": residual, "checks": checks, "state": None, "sweep": None}


def run_activity_crash(case: Case) -> dict:
    control = positive_control(case) and activity_control(case)
    case.search.close()
    meta = {"memory_id": case.target.memory_id, "activity_id": case.activity_id}
    (case.folder / "meta.json").write_text(json.dumps(meta))
    done = subprocess.run([sys.executable, __file__, "--child", str(case.folder), json.dumps(case.item)],
                          capture_output=True, text=True, timeout=600, check=False,
                          env={**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT / "src"), str(ROOT)])})
    checks = {"control": control, "killed_at_the_point": done.returncode == 9}
    search = case.open()  # recovery runs here
    if case.item["point"] == "inside_transaction":
        checks["whole_and_no_journal"] = (search.store.journal_for(case.target.memory_id) == []
                                          and bool(raw_hits(case, case.item["activity_words"], [])))
        remove_activity(case, search)
    after = judge_activity(case, search)
    search.close()
    migrations.restore(case.path, migrations.list_backups(case.path)[0], namespace=str(NS))
    search = case.open()
    residual = after["residual"] + [f"after_restore:{h}" for h in judge_activity(case, search)["residual"]]
    search.close()
    return {"residual": residual, "checks": checks, "state": None, "sweep": None}


def positive_control(case: Case) -> bool:
    """Before deleting, the judge must be able to see the words and the vector: otherwise a pass means nothing."""
    found = raw_hits(case, case.words(), case.vectors[-1:])
    backups = [h for h in found if "backups/" in h]
    return (all(any(w in hit for hit in found) for w in case.words()[:3]) and any("vector" in h for h in found)
            and (not case.item["backups"] or any(case.item["words"][0] in h for h in backups))
            and bool(index_hits(case, case.search)))


def state_of(search: MemorySearch, memory_id: str) -> tuple[str, str, int]:
    row = search.store.journal_for(memory_id)[-1]
    return row.state.value, row.sweep, len(row.fingerprints)


def restore_oldest(case: Case) -> dict:
    """Close, put the oldest backup (made before the deletion) back, and judge again."""
    migrations.restore(case.path, migrations.list_backups(case.path)[0], namespace=str(NS))
    search = case.open()
    try:
        return judge(case, search)
    finally:
        search.close()


def run_matrix(case: Case) -> dict:
    item = case.item
    control = positive_control(case)
    result = Deletion(case.search).delete(case.target.memory_id, Actor.HUMAN, NOW,
                                          forget_claims=item["claim"] == "forget")
    after = judge(case, case.search)
    state = state_of(case.search, case.target.memory_id)
    checks = {
        "control": control,
        "journal_done": state[0] == JournalState.DONE.value and state[2] == 0,
        "claim_listed_as_told": bool(result.claims_resting_only_on_it) == (item["claim"] in ("keep", "forget")),
        "export_named": result.exported_copies == ((str(case.export),) if case.export else ()),
        "export_untouched": case.export is None or item["words"][0] in case.export.read_text(),
    }
    case.search.close()
    residual = after["residual"]
    kept = [after["kept_claim_present"]]
    if item["backups"]:
        restored = restore_oldest(case)
        residual += [f"after_restore:{h}" for h in restored["residual"]]
        kept.append(restored["kept_claim_present"])
    checks["kept_claim_kept"] = all(k is not False for k in kept)
    return {"residual": residual, "checks": checks, "state": state[0], "sweep": state[1]}


def child(folder: Path, item_json: str) -> None:
    """The part of a crash case that is really killed: delete, and stop the process dead at the named point."""
    item = json.loads(item_json)
    meta = json.loads((folder / "meta.json").read_text())
    delete_module.outside_locations = list
    search = MemorySearch.open(folder / "data", NS, FastEmbedEmbedder(DEFAULT_MODEL, ROOT / "data" / "models"),
                               item["backend"])
    point = item["point"]
    if item["arm"] == "activity_crash" and point == "mid_backup_wipe":
        wipe, calls = migrations.wipe_activity, []

        def wipe_then_stop(*args):  # the first call is the live file; the second is the first backup
            done = wipe(*args)
            calls.append(done)
            if len(calls) == 2:
                os._exit(9)
            return done

        migrations.wipe_activity = wipe_then_stop
    if item["arm"] == "activity_crash" and item["mode"] == "direct":
        Activities(search.store, None, None, lambda: 1_800_000_000_000).forget(meta["activity_id"], Actor.HUMAN)
        os._exit(0)
    if point == "inside_transaction":
        original = search.store.journal_start
        search.store.journal_start = lambda *a, **k: (original(*a, **k), os._exit(9))
    if point == "mid_backup_wipe" and item["arm"] != "activity_crash":
        name = "_wipe_claim" if item["claim"] == "forget" else "_wipe_one"
        wipe = getattr(migrations, name)
        setattr(migrations, name, lambda *a: (wipe(*a), os._exit(9)))
    hook = (lambda step: os._exit(9) if step == point else None)
    Deletion(search, after_step=hook).delete(meta["memory_id"], Actor.HUMAN, NOW,
                                             forget_claims=item["claim"] == "forget"
                                             or item.get("mode") == "memory_forget")
    os._exit(0)  # the point was never reached


def run_crash(case: Case) -> dict:
    item = case.item
    control = positive_control(case)
    case.search.close()
    (case.folder / "meta.json").write_text(json.dumps({"memory_id": case.target.memory_id}))
    done = subprocess.run([sys.executable, __file__, "--child", str(case.folder), json.dumps(item)],
                          capture_output=True, text=True, timeout=600, check=False,
                          env={**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT / "src"), str(ROOT)])})
    checks = {"control": control, "killed_at_the_point": done.returncode == 9}

    # Before recovery runs: after the database step the content must already be out of reach.
    finish = MemorySearch._finish_interrupted_deletions
    MemorySearch._finish_interrupted_deletions = lambda self: None
    try:
        search = case.open()
        before_recovery = retrieval_hits(case, search)
        search.close()
    finally:
        MemorySearch._finish_interrupted_deletions = finish

    search = case.open()  # recovery runs here
    nothing_happened = point_not_committed = item["point"] == "inside_transaction"
    if point_not_committed:
        checks["whole_and_no_journal"] = (search.store.get(case.target.memory_id).content == item["new_text"]
                                          and search.store.journal_for(case.target.memory_id) == [])
        Deletion(search).delete(case.target.memory_id, Actor.HUMAN, NOW, forget_claims=item["claim"] == "forget")
    else:
        checks["no_content_before_recovery"] = not before_recovery
    after = judge(case, search)
    state = state_of(search, case.target.memory_id)
    checks["journal_done"] = state[0] == JournalState.DONE.value and state[2] == 0
    search.close()
    residual = after["residual"] + [f"after_restore:{h}" for h in restore_oldest(case)["residual"]]
    return {"residual": residual, "checks": checks, "state": state[0], "sweep": state[1],
            "nothing_happened_first": nothing_happened}


def run_turn(case: Case) -> dict:
    """The same words are also in a saved conversation turn. Deleting the memory does not delete the turn (T-S2-09):
    the system must not call that clean, and removing the turn's text must then remove the last copy, both now and
    after an old backup is put back. Removed the way the app would: no extra clean-up is called by the experiment."""
    control = positive_control(case)
    Deletion(case.search).delete(case.target.memory_id, Actor.HUMAN, NOW)
    state = state_of(case.search, case.target.memory_id)
    with_turn = judge(case, case.search)["residual"]
    log = TurnLog(case.search.store, lambda: 1_800_000_000_000)
    removal = case.item["removal"]
    if removal == "erase":
        log.erase_turn(case.turn_id)
    elif removal == "conversation":
        log.delete_conversation("conv-1")
    elif removal == "expire":
        log.run_expiry(1_800_000_000_000 + 400 * DAY_MS)
    else:
        log.redact(case.turn_id, "[removed]")
    case.search.close()
    search = case.open()
    residual = [f"after_{removal}:{h}" for h in judge(case, search)["residual"]]
    search.close()
    residual += [f"after_{removal}_and_restore:{h}" for h in restore_oldest(case)["residual"]]
    return {"residual": residual, "checks": {"control": control, "not_called_clean": state[0] == "needs_review"},
            "state": state[0], "sweep": state[1], "held_by_turn": len(with_turn)}


def run_all(items: list[dict]) -> dict:
    delete_module.outside_locations = list  # the real model server logs and diagnostics file are not part of this
    embedder = FastEmbedEmbedder(DEFAULT_MODEL, ROOT / "data" / "models")
    rows = []
    with tempfile.TemporaryDirectory() as temp:
        for item in items:
            folder = Path(temp) / item["case"]
            folder.mkdir()
            try:
                case = Case(folder, item, embedder)
                row = {"matrix": run_matrix, "crash": run_crash, "turn": run_turn, "activity": run_activity,
                       "activity_crash": run_activity_crash}[item["arm"]](case)
            except Exception as error:  # noqa: BLE001  a case that cannot run is a failure, not a skipped case
                row = {"residual": [], "checks": {"ran": False}, "error": f"{type(error).__name__}: {error}"}
            row |= {k: item[k] for k in ("case", "arm", "backend", "claim", "backups", "updated", "export")}
            row["point"], row["removal"] = item.get("point"), item.get("removal")
            row["mode"] = item.get("mode")
            row["passed"] = not row["residual"] and all(row["checks"].values())
            rows.append(row)
            print(row["case"], row["arm"], "pass" if row["passed"] else "FAIL", flush=True)
    return {"rows": rows}


def summarise(rows: list[dict]) -> dict:
    def metric(values: list[bool]) -> dict:
        rate = sum(values) / len(values)
        upper = 3 / len(values) if rate == 0 else rate  # rule of three when nothing was seen
        return {"value": rate, "ci_low": 0 if rate == 0 else rate, "ci_high": upper, "n": len(values)}

    turns = [r for r in rows if r["arm"] == "turn"]
    return {
        "residual_hit_rate_matrix": metric([bool(r["residual"]) for r in rows if r["arm"] == "matrix"]),
        "residual_hit_rate_crash": metric([bool(r["residual"]) for r in rows if r["arm"] == "crash"]),
        "residual_hit_rate_turn_removal": metric([bool(r["residual"]) for r in turns]),
        "residual_hit_rate_activity": metric([bool(r["residual"]) for r in rows
                                              if r["arm"].startswith("activity")]),
        "failed_case_rate": metric([not r["passed"] for r in rows]),
    }


def build_result(items: list[dict], manifest: dict, explore: bool) -> dict:
    rows = run_all(items)["rows"]
    metrics = summarise(rows)
    passed = all(r["passed"] for r in rows)
    model_files = sorted((ROOT / "data" / "models").glob("models--nomic*/snapshots/*"))
    git = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                         check=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "src"], cwd=ROOT, capture_output=True,
                           text=True, check=True).stdout.strip()
    return {
        "experiment_id": "EXP-06", "date": datetime.datetime.now(tz=datetime.UTC).date().isoformat(), "git_commit": git,
        "uncommitted_source": bool(dirty), "dataset_manifest_hashes": [manifest["manifest_hash"]],
        "models": [{"name": DEFAULT_MODEL, "digest": model_files[-1].name if model_files else "unknown"}],
        "library_lock_hash": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
        "seeds": [SEED], "prompts": [], "hardware": f"{platform.machine()} {platform.system()} {platform.release()}",
        "command": "PYTHONPATH=src uv run python experiments/memory/exp06_delete/run.py" + (" --explore" if explore else ""),
        "metrics": metrics,
        "decision_rule": "Binary: any residual hit, or any failed check, fails (file 06 EXP-06, file 11).",
        "verdict": "keep" if passed else "reject",
        "cases": {arm: sum(r["arm"] == arm for r in rows)
                  for arm in ("matrix", "crash", "turn", "activity", "activity_crash")},
        "failures": [r for r in rows if not r["passed"]],
        "rows": rows,
    }


if __name__ == "__main__":
    if sys.argv[1:2] == ["--child"]:
        child(Path(sys.argv[2]), sys.argv[3])
    parser = argparse.ArgumentParser()
    parser.add_argument("--explore", action="store_true", help="a trial run: kept apart, never decides")
    parser.add_argument("--only", help="with --explore: only cases whose id starts with this")
    args = parser.parse_args()
    items = make_items()
    (HERE / "items.jsonl").write_text("".join(json.dumps(i, sort_keys=True) + "\n" for i in items))
    manifest = write_manifest([HERE / "items.jsonl"], HERE / "manifest.json", name="exp06-" + DATASET)
    if args.explore:
        chosen = [i for i in items if not args.only or i["case"].startswith(tuple(args.only.split(",")))]
        result = build_result(chosen, manifest, True)
        (Path(tempfile.gettempdir()) / "exp06-explore.json").write_text(json.dumps(result, indent=1))
    else:
        final_run(HERE, DATASET, lambda: build_result(items, manifest, False))
        result = json.loads((HERE / f"result-{DATASET}.json").read_text())
    print(result["verdict"], json.dumps(result["metrics"]))
    print(json.dumps(result["failures"][:4], indent=1)[:4000])

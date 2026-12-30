"""Command line: `uv run eq-memory <command>`. For trying the memory by hand."""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

from eq_memory import migrations
from eq_memory.delete import Deletion, statement
from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder
from eq_memory.export import export_memories
from eq_memory.model import (
    Actor,
    DeleteReason,
    Kind,
    MemoryError_,
    Namespace,
    SourceType,
)
from eq_memory.retrieval import DEFAULT_BACKEND, MemorySearch
from eq_memory.sqlite_store import check_audit


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="eq-memory")
    parser.add_argument("--data-dir", type=Path, default=Path("data/memory"),
                        help="where memory files are kept (default: data/memory)")
    parser.add_argument("--model-cache", type=Path, default=Path("data/models"),
                        help="where embedding model files are cached")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="embedding model name")
    parser.add_argument("--backend", default=DEFAULT_BACKEND,
                        choices=["turbovec", "exact"], help="vector index backend")
    parser.add_argument("--user", default="shashi", help="user id (namespace)")
    parser.add_argument("--space", default="personal", help="memory space (namespace)")
    commands = parser.add_subparsers(dest="command", required=True)

    add = commands.add_parser("add", help="store one memory")
    add.add_argument("text")
    add.add_argument("--kind", default="episodic", choices=[k.value for k in Kind])
    add.add_argument("--importance", type=int, default=None,
                     help="1 to 10 (default: suggested from the kind)")
    add.add_argument("--dont-raise", action="store_true")
    add.add_argument("--restricted", action="store_true")

    search = commands.add_parser("search", help="find related memories")
    search.add_argument("query")
    search.add_argument("-k", type=int, default=5)
    search.add_argument("--user-initiated", action="store_true",
                        help="include 'don't bring this up' and restricted memories")
    search.add_argument("--explain", action="store_true",
                        help="show relevance, importance, accessibility and profile")
    search.add_argument("--profile", choices=["default", "goal_identity", "recent"],
                        default=None, help="weight profile (default: chosen from the question)")

    cleanup = commands.add_parser(
        "cleanup-candidates", help="list faded memories for review (changes nothing)")
    cleanup.add_argument("--limit", type=int, default=20)

    delete = commands.add_parser("delete", help="delete one memory and its vector")
    delete.add_argument("memory_id")
    delete.add_argument("--reason", choices=[r.value for r in DeleteReason], default=DeleteReason.USER_REQUESTED.value)

    export = commands.add_parser("export", help="write memories to a new file (recorded)")
    export.add_argument("--out", type=Path, required=True, help="the new file")
    export.add_argument("--id", action="append", dest="ids", help="only this memory (repeatable)")

    commands.add_parser("rebuild", help="rebuild the search index from stored vectors")
    commands.add_parser("stats", help="show counts")

    commands.add_parser("backups", help="list the database backups")
    commands.add_parser("audit-verify", help="check that the audit log was not changed")
    restore = commands.add_parser("restore", help="put a backup back (close EQ first)")
    restore.add_argument("backup", type=Path, help="a file shown by `backups`")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command in ("backups", "restore", "audit-verify"):  # no model and no open database needed
            return _backups(args)
        embedder = FastEmbedEmbedder(args.model, args.model_cache)
        memory = MemorySearch.open(
            args.data_dir, Namespace(args.user, args.space), embedder, args.backend
        )
        try:
            return _run(args, memory)
        finally:
            memory.close()
    except (MemoryError_, ValueError, OSError, sqlite3.Error) as error:
        print(f"{args.command} failed: {error}", file=sys.stderr)
        return 1


def _backups(args: argparse.Namespace) -> int:
    namespace = Namespace(args.user, args.space)
    db_path = args.data_dir / namespace.user_id / f"{namespace.memory_space}.db"
    if args.command == "audit-verify":
        problem = check_audit(db_path)
        print(problem or "audit log is intact")
        return 1 if problem else 0
    if args.command == "backups":
        found = migrations.list_backups(db_path)
        for path in found:
            print(path)
        if not found:
            print("no backups")
        return 0
    saved = migrations.restore(db_path, args.backup, namespace=str(namespace))
    print(f"restored from {args.backup}")
    print("changes made after that backup are undone (deletions are kept): check anything you had hidden or archived")
    if saved:
        print(f"the replaced database was saved as {saved}")
    return 0


def _run(args: argparse.Namespace, memory: MemorySearch) -> int:
    if args.command == "add":
        record = memory.add_memory(
            args.text, Kind(args.kind), SourceType.USER, Actor.HUMAN,
            importance=args.importance, dont_raise=args.dont_raise,
            restricted=args.restricted,
        )
        print(f"stored {record.memory_id} (slot {record.slot_id})")
    elif args.command == "search":
        hits = memory.search(args.query, args.k, user_initiated=args.user_initiated, purpose="view",
                             profile=args.profile)
        if not hits:
            print("no matches")
        for hit in hits:
            flags = [f for f, on in (("dont_raise", hit.record.dont_raise),
                                     ("restricted", hit.record.restricted)) if on]
            suffix = f"  [{', '.join(flags)}]" if flags else ""
            print(f"{hit.score:.3f}  {hit.record.memory_id}  {hit.record.content}{suffix}")
            if args.explain:
                print(f"       profile={hit.profile} relevance={hit.relevance:.3f}"
                      f" (scaled {hit.relevance_scaled:.2f}) importance={hit.record.importance}"
                      f" ({hit.importance_scaled:.2f}) accessibility={hit.accessibility:.2f}"
                      f" uses={hit.use_count} boost={hit.boost:.2f}")
    elif args.command == "cleanup-candidates":
        found = memory.cleanup_candidates(limit=args.limit)
        if not found:
            print("nothing to review")
        for record, accessibility in found:
            print(f"{accessibility:.3f}  {record.memory_id}  {record.content}")
        print("(listing only; nothing was changed)")
    elif args.command == "delete":
        result = Deletion(memory).delete(args.memory_id, Actor.HUMAN, args.reason)
        print(f"deleted {args.memory_id}")
        print(statement(result))
    elif args.command == "export":
        count = export_memories(memory, args.out, args.ids)
        print(f"wrote {count} memories to {args.out}; a later deletion cannot reach this file")
    elif args.command == "rebuild":
        memory.rebuild_index()
        print(f"index rebuilt: {len(memory.index)} vectors")
    elif args.command == "stats":
        print(f"memories: {memory.store.count()}  vectors: {memory.store.count_embeddings()}"
              f"  index: {len(memory.index)}  backend: {memory.backend}"
              f"  model: {memory.embedder.name}")
    return 0

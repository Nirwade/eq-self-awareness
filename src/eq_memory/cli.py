"""Command line: `uv run eq-memory <command>`. For trying the memory by hand."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder
from eq_memory.model import (
    Actor,
    DeleteReason,
    Kind,
    MemoryError_,
    Namespace,
    SourceType,
)
from eq_memory.retrieval import DEFAULT_BACKEND, MemorySearch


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

    commands.add_parser("rebuild", help="rebuild the search index from stored vectors")
    commands.add_parser("stats", help="show counts")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        embedder = FastEmbedEmbedder(args.model, args.model_cache)
        memory = MemorySearch.open(
            args.data_dir, Namespace(args.user, args.space), embedder, args.backend
        )
        try:
            return _run(args, memory)
        finally:
            memory.close()
    except (MemoryError_, ValueError) as error:
        print(f"{args.command} failed: {error}", file=sys.stderr)
        return 1


def _run(args: argparse.Namespace, memory: MemorySearch) -> int:
    if args.command == "add":
        record = memory.add_memory(
            args.text, Kind(args.kind), SourceType.USER, Actor.HUMAN,
            importance=args.importance, dont_raise=args.dont_raise,
            restricted=args.restricted,
        )
        print(f"stored {record.memory_id} (slot {record.slot_id})")
    elif args.command == "search":
        hits = memory.search(args.query, args.k, user_initiated=args.user_initiated,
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
        memory.delete(args.memory_id, Actor.HUMAN, args.reason)
        print(f"deleted {args.memory_id}")
    elif args.command == "rebuild":
        memory.rebuild_index()
        print(f"index rebuilt: {len(memory.index)} vectors")
    elif args.command == "stats":
        print(f"memories: {memory.store.count()}  vectors: {memory.store.count_embeddings()}"
              f"  index: {len(memory.index)}  backend: {memory.backend}"
              f"  model: {memory.embedder.name}")
    return 0

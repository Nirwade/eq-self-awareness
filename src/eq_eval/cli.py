"""Command line: `uv run eq-eval validate|run ...`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from eq_eval.conditions import CONDITIONS
from eq_eval.runner import run, summarise, write
from eq_eval.scenario import ScenarioError, load_scenarios
from eq_layer.llm import DEFAULT_MODEL, LlmError, OllamaClient


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="eq-eval")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("validate", help="check scenario files")
    check.add_argument("path", type=Path)
    go = commands.add_parser("run", help="run scenarios under one condition")
    go.add_argument("path", type=Path)
    go.add_argument("--condition", choices=sorted(CONDITIONS), default="plain")
    go.add_argument("--model", default=DEFAULT_MODEL)
    go.add_argument("--out", type=Path, default=None, help="folder for results.jsonl and summary.md")
    args = parser.parse_args(argv)
    try:
        scenarios = load_scenarios(args.path)
        if args.command == "validate":
            print(f"{len(scenarios)} scenarios valid")
            return 0
        client = OllamaClient(model=args.model)
        rows = run(scenarios, CONDITIONS[args.condition], client, args.model)
    except (ScenarioError, LlmError, NotImplementedError, OSError) as error:
        print(f"{args.command} failed: {error}", file=sys.stderr)
        return 1
    if args.out:
        write(rows, args.out)
    print(summarise(rows))
    return 0

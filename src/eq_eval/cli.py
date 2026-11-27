"""Command line: `uv run eq-eval validate|run ...`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from eq_eval import actions, actions_v2
from eq_eval.conditions import CONDITIONS
from eq_eval.generator import generate
from eq_eval.runner import run, summarise, write
from eq_eval.scenario import ScenarioError, load_scenarios, scenario_to_dict
from eq_layer.llm import DEFAULT_MODEL, LlmError, OllamaClient


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="eq-eval")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("validate", help="check scenario files")
    check.add_argument("path", type=Path)
    gen = commands.add_parser("generate", help="write generated scenarios (synthetic, seeded)")
    gen.add_argument("--seed", type=int, nargs="+", default=[1])
    gen.add_argument("--facts", type=int, default=8)
    gen.add_argument("--out", type=Path, required=True, help="JSON file to write")
    act = commands.add_parser("actions", help="write the labelled memory-action dataset (synthetic, seeded)")
    act.add_argument("--seed", type=int, default=1)
    act.add_argument("--out", type=Path, required=True, help="folder for train, val and test files")
    act.add_argument("--version", choices=("1", "2", "2.1"), default="1", help="dataset version (2 is harder; 2.1 applies D-071)")
    go = commands.add_parser("run", help="run scenarios under one condition")
    go.add_argument("path", type=Path)
    go.add_argument("--condition", choices=sorted(CONDITIONS), default="plain")
    go.add_argument("--model", default=DEFAULT_MODEL)
    go.add_argument("--out", type=Path, default=None, help="folder for results.jsonl and summary.md")
    args = parser.parse_args(argv)
    if args.command == "generate":
        batch = [scenario_to_dict(generate(seed, n_facts=args.facts)) for seed in args.seed]
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(batch, indent=1), encoding="utf-8")
        print(f"wrote {len(batch)} scenarios to {args.out}")
        return 0
    if args.command == "actions":
        build = {"1": actions.build, "2": actions_v2.build, "2.1": actions_v2.build_v2_1}[args.version]
        print(json.dumps(actions.write(build(args.seed), args.out), indent=1))
        return 0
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

"""Run probes under one condition and write results and a summary table."""

from __future__ import annotations

import json
import time
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path

from eq_eval.scenario import Scenario


def run(scenarios: list[Scenario], condition: Callable, llm, model: str) -> list[dict]:
    rows = []
    context = getattr(llm, "num_ctx", None)
    for scenario in scenarios:
        for probe in scenario.probes:
            started = time.perf_counter()
            answer, prompt_tokens = condition(scenario, probe, llm)
            rows.append({
                "scenario_id": scenario.id,
                "probe_id": probe.id,
                "behaviour": probe.behaviour,
                "pair": probe.pair,
                "condition": condition.__name__,
                "model": model,
                "passed": probe.check.passes(answer),
                "answer": answer,
                "prompt_tokens": prompt_tokens,
                "context_limit_hit": bool(context and prompt_tokens >= context - 8),
                "latency_ms": round((time.perf_counter() - started) * 1000, 1),
            })
    return rows


def units(rows: list[dict]) -> list[tuple[str, bool]]:
    """Scored units: a paired probe set (such as a forget) passes only if every part passes."""
    grouped: dict[tuple, list[bool]] = defaultdict(list)
    behaviour: dict[tuple, str] = {}
    for row in rows:
        key = (row["scenario_id"], row["pair"] or row["probe_id"])
        grouped[key].append(row["passed"])
        behaviour[key] = row["behaviour"]
    return [(behaviour[key], all(flags)) for key, flags in grouped.items()]


def summarise(rows: list[dict]) -> str:
    scored = units(rows)
    by_behaviour: dict[str, list[bool]] = defaultdict(list)
    for name, ok in scored:
        by_behaviour[name].append(ok)
    first = rows[0] if rows else {"condition": "-", "model": "-"}
    cut = sum(r["context_limit_hit"] for r in rows)
    lines = [
        (f"Condition: {first['condition']}   Model: {first['model']}   Probes: {len(rows)}   "
         f"Scored units: {len(scored)}   Prompts at the context limit: {cut}"),
        "",
        "| Behaviour | Passed | Total | Rate |",
        "|---|---|---|---|",
    ]
    for name in sorted(by_behaviour):
        flags = by_behaviour[name]
        lines.append(f"| {name} | {sum(flags)} | {len(flags)} | {sum(flags) / len(flags):.0%} |")
    flags = [ok for _, ok in scored]
    if flags:
        lines.append(f"| all | {sum(flags)} | {len(flags)} | {sum(flags) / len(flags):.0%} |")
    return "\n".join(lines) + "\n"


def write(rows: list[dict], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "results.jsonl").open("w", encoding="utf-8") as handle:
        handle.writelines(json.dumps(row) + "\n" for row in rows)
    (out_dir / "summary.md").write_text(summarise(rows), encoding="utf-8")

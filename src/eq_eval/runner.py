"""Run scenarios under one condition and write results and a summary table."""

from __future__ import annotations

import json
import time
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path

from eq_eval.scenario import Scenario


def run(scenarios: list[Scenario], condition: Callable, llm, model: str) -> list[dict]:
    rows = []
    for scenario in scenarios:
        started = time.perf_counter()
        answer = condition(scenario, llm)
        rows.append({
            "scenario_id": scenario.id,
            "behaviour": scenario.behaviour,
            "condition": condition.__name__,
            "model": model,
            "passed": scenario.check.passes(answer),
            "answer": answer,
            "latency_ms": round((time.perf_counter() - started) * 1000, 1),
        })
    return rows


def summarise(rows: list[dict]) -> str:
    by_behaviour: dict[str, list[bool]] = defaultdict(list)
    for row in rows:
        by_behaviour[row["behaviour"]].append(row["passed"])
    first = rows[0] if rows else {"condition": "-", "model": "-"}
    lines = [
        f"Condition: {first['condition']}   Model: {first['model']}   Scenarios: {len(rows)}",
        "",
        "| Behaviour | Passed | Total | Rate |",
        "|---|---|---|---|",
    ]
    for behaviour in sorted(by_behaviour):
        flags = by_behaviour[behaviour]
        lines.append(f"| {behaviour} | {sum(flags)} | {len(flags)} | {sum(flags) / len(flags):.0%} |")
    flags = [r["passed"] for r in rows]
    if flags:
        lines.append(f"| all | {sum(flags)} | {len(flags)} | {sum(flags) / len(flags):.0%} |")
    return "\n".join(lines) + "\n"


def write(rows: list[dict], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "results.jsonl").open("w", encoding="utf-8") as handle:
        handle.writelines(json.dumps(row) + "\n" for row in rows)
    (out_dir / "summary.md").write_text(summarise(rows), encoding="utf-8")

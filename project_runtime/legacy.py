"""Work that existed before the task system. Each item is adopted through the normal lifecycle, so it only
becomes `completed` if its tests pass now, with the runner's own output as evidence (not a claim)."""

from __future__ import annotations


def _leg(n: int, title: str, tests: list[str], src: list[str], note: str) -> dict:
    return {
        "id": f"T-LEG-{n:02d}", "stage": "LEG", "title": title, "kind": "code", "legacy": True,
        "files": ", ".join(src), "acceptance": [f"Tests for this component pass now ({note})"],
        "evidence_expected": "pytest output from the runner", "deps": [], "dep_notes": [], "hours": None,
        "checks": [{"tool": "pytest", "args": tests, "inputs": tests + src, "covers": [0], "no_skips": True}],
    }


LEGACY_TASKS = [
    _leg(1, "Ingest and extract documents (MVP-0)", ["tests/test_ingest.py", "tests/test_extract.py", "tests/test_cli.py", "tests/test_environment.py"], ["src/ai_data_worker"], "module tests"),
    _leg(2, "Memory record store (MVP-1)", ["tests/test_memory.py"], ["src/eq_memory"], "module tests"),
    _leg(3, "Embeddings and vector retrieval (MVP-2)", ["tests/test_retrieval.py", "tests/test_semantic_search.py"], ["src/eq_memory"], "module tests"),
    _leg(4, "Staged ranking (MVP-3)", ["tests/test_ranking.py", "tests/test_ranking_quality.py"], ["src/eq_memory"], "module tests"),
    _leg(5, "Memory lifecycle schema v3 (E-L)", ["tests/test_lifecycle.py", "tests/test_lifecycle_store.py"], ["src/eq_memory"], "module tests"),
    _leg(6, "Local Llama client and privacy guard", ["tests/test_llm_client.py", "tests/test_privacy_guard.py"], ["src/eq_layer"], "module tests"),
    _leg(7, "Evaluation harness and scenario generator", ["tests/test_eval_harness.py", "tests/test_eval_logic.py"], ["src/eq_eval"], "module tests"),
    _leg(8, "Chat UI (EQ Lab)", ["tests/test_chat_app.py"], ["src/eq_ui"], "module tests"),
    _leg(9, "Labelled action datasets v1 and v2", ["tests/test_actions_dataset.py", "tests/test_actions_v2.py"], ["src/eq_eval"], "module tests"),
    _leg(10, "Quantum Q0 environment and fundamentals", ["tests/test_quantum_q0.py"], ["src/eq_quantum"], "module tests; skips count as not passing"),
    _leg(11, "Pair signals (reranker, NLI) for the write path", ["tests/test_pair_signals.py"], ["src/eq_eval"], "module tests"),
]

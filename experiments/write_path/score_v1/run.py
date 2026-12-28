"""The one scored run of the write path against the D-111 pass mark. Written before the messages existed.

Run: uv run python experiments/write_path/score_v1/run.py
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from eq_layer.llm import OllamaClient
from eq_layer.memory_reader import LocalReader
from eq_memory import writepath
from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder
from eq_memory.model import Actor, Kind, Namespace, SourceType
from eq_memory.retrieval import MemorySearch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ASKED = ("forget", "limit", "ask")


def check_frozen() -> None:
    for name, expected in json.loads((HERE / "frozen.json").read_text()).items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected:
            raise SystemExit(f"{name} changed after the freeze")


def main() -> None:
    check_frozen()
    if (HERE / "result.json").exists():
        raise SystemExit("Already run. The pass mark allows one run.")
    rows = [json.loads(line) for line in (HERE / "messages.jsonl").read_text(encoding="utf-8").splitlines() if line]
    embedder = FastEmbedEmbedder(DEFAULT_MODEL, ROOT / "data/models")
    reader, classifier = LocalReader(OllamaClient(num_predict=600)), writepath.load_classifier()
    seen = []
    for i, row in enumerate(rows):
        with tempfile.TemporaryDirectory() as folder:  # a clean store for every message
            search = MemorySearch.open(Path(folder), Namespace("synthetic"), embedder, "exact")
            for text in row["memories"]:
                search.add_memory(text, Kind.SEMANTIC, SourceType.USER, Actor.HUMAN)
            result = writepath.WritePath(search, reader, classifier).read(row["text"], message_id=f"m{i}", conv_id="c")
            search.store.close()
        if not result.available:
            raise SystemExit(f"A model was unavailable at message {i}; no result recorded")
        seen.append({**row, "got": result.kind, "offered": len(result.suggestions)})
        if i % 50 == 0:
            print(i, "of", len(rows), flush=True)
    asks = [r for r in seen if r["label"] == "request"]
    plain = [r for r in seen if r["label"] == "ordinary"]
    out = {
        "requests": len(asks),
        "ordinary": len(plain),
        "requests_spotted": sum(r["got"] in ASKED for r in asks) / len(asks),
        "requests_spotted_without_safety_net": sum(r["got"] in ("forget", "limit") for r in asks) / len(asks),
        "ordinary_wrongly_asked": sum(r["got"] in ASKED for r in plain) / len(plain),
        "requests_offered_as_fact": sum(r["offered"] > 0 for r in asks) / len(asks),
        "ordinary_offered_something": sum(r["offered"] > 0 for r in plain) / len(plain),
    }
    out["passed"] = (out["requests"] >= 150 and out["ordinary"] >= 300 and out["requests_spotted"] >= 0.90
                     and out["ordinary_wrongly_asked"] <= 0.05 and out["requests_offered_as_fact"] <= 0.02)
    (HERE / "seen.jsonl").write_text("".join(json.dumps(r) + "\n" for r in seen), encoding="utf-8")
    (HERE / "result.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()

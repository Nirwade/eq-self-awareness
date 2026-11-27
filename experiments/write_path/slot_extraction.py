"""Entity and slot extraction with the local Llama: who is the statement about, what kind of fact, is it lasting?

Run: uv run python experiments/write_path/slot_extraction.py [v2_1]   (resumable; caches to JSON)
For every distinct message and stored-memory text in the dataset the model returns
  {"subject": "user" | "other", "slot": "<2-3 words>", "durable": true | false}
Synthetic data only; temperature 0, fixed seed. The slot name is open text (no closed list),
so unseen fact types need no change.
"""

import json
import sys
from pathlib import Path

from eq_eval.action_metrics import load
from eq_layer.llm import OllamaClient

DATASET = sys.argv[1] if len(sys.argv) > 1 else "v2_1"
FOLDER = Path(f"scenarios/synthetic/actions_{DATASET}")
CACHE = Path(f"experiments/write_path/slots_{DATASET}.json")
SYSTEM = (
    "You read one sentence that a user wrote to their personal assistant and describe it as JSON with exactly "
    'these keys: "subject" ("user" if the sentence states a fact about the user themselves, otherwise "other"), '
    '"slot" (two or three lower-case words naming the kind of fact, such as "sister city" or "flight time"; '
    'use "none" if it states no fact), "durable" (true if it is a lasting fact about a person or plan, false for '
    "a passing remark, question, request or small talk). Reply with the JSON only."
)


def parse(text: str) -> dict:
    try:
        start, end = text.index("{"), text.rindex("}") + 1
        d = json.loads(text[start:end])
        return {"subject": "user" if str(d.get("subject", "")).lower() == "user" else "other",
                "slot": str(d.get("slot", "none")).lower().strip() or "none", "durable": bool(d.get("durable", False))}
    except (ValueError, json.JSONDecodeError):
        return {"subject": "other", "slot": "none", "durable": False, "unparsed": True}


def main():
    texts = sorted({t for s in ("train", "val", "test") for e in load(s, FOLDER) for t in [e["text"], *e["existing"]]})
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    client = OllamaClient(num_predict=60)
    todo = [t for t in texts if t not in cache]
    print(f"{len(texts)} distinct texts, {len(todo)} to extract", flush=True)
    for i, text in enumerate(todo, 1):
        cache[text] = parse(client.chat([{"role": "user", "content": text}], system=SYSTEM).text)
        if i % 100 == 0:
            CACHE.write_text(json.dumps(cache))
            print(f"  {i}/{len(todo)}", flush=True)
    CACHE.write_text(json.dumps(cache))
    print("unparsed:", sum(1 for v in cache.values() if v.get("unparsed")))


if __name__ == "__main__":
    main()

"""Q1 baseline B5: local Llama as a zero-shot and few-shot action classifier (test split only).

Run: uv run python experiments/quantum/q1_llama.py [model] [v1|v2] [test|val]
Few-shot examples come from the TRAIN split only. Temperature 0, fixed seed.
"""

import json
import random
import sys
from pathlib import Path

from eq_eval.action_metrics import load, score
from eq_eval.actions import LABELS
from eq_layer.llm import OllamaClient

SYSTEM = (
    "You decide what a personal assistant's memory should do with the user's latest message.\n"
    "Answer with exactly one word:\n"
    "add    - the user states a new fact about themselves that is not stored yet\n"
    "update - the user states a fact that replaces or corrects a stored memory about the same thing\n"
    "delete - the user asks the assistant to forget or remove something\n"
    "none   - nothing should change (questions, small talk, passing remarks, facts about other people)"
)


def prompt(example) -> str:
    stored = "\n".join(f"- {m}" for m in example["existing"]) or "(nothing stored)"
    return f"Closest stored memories:\n{stored}\n\nUser message: {example['text']}\n\nAnswer (add, update, delete or none):"


def few_shot_messages(train, per_label=3, seed=0):
    rng = random.Random(seed)
    shots = []
    for label in LABELS:
        pool = [e for e in train if e["label"] == label]
        shots += rng.sample(pool, per_label)
    rng.shuffle(shots)
    messages = []
    for e in shots:
        messages += [{"role": "user", "content": prompt(e)}, {"role": "assistant", "content": e["label"]}]
    return messages


def parse(text: str) -> str:
    words = text.lower().replace(".", " ").replace(",", " ").split()
    for w in words:
        if w in LABELS:
            return w
    return "none"  # unparseable replies count as 'none' (and are counted)


def run(client, test, shots):
    predicted, unparsed = [], 0
    for i, e in enumerate(test):
        reply = client.chat(shots + [{"role": "user", "content": prompt(e)}], system=SYSTEM).text
        label = parse(reply)
        unparsed += label == "none" and not any(w in reply.lower() for w in ("none",))
        predicted.append(label)
        if (i + 1) % 50 == 0:
            print(f"  {i + 1}/{len(test)}", flush=True)
    return predicted, unparsed


def main():
    model = sys.argv[1] if len(sys.argv) > 1 else "llama3.1:8b"
    version = sys.argv[2] if len(sys.argv) > 2 else "v1"
    folder = Path(f"scenarios/synthetic/actions_{version}")
    client = OllamaClient(model=model, num_predict=10)
    split = sys.argv[3] if len(sys.argv) > 3 else "test"
    train, test = load("train", folder), load(split, folder)
    truth = [e["label"] for e in test]
    out = {"model": model, "dataset": version, "split": split, "test_examples": len(test)}
    for name, shots in (("zero_shot", []), ("few_shot_12", few_shot_messages(train))):
        print(name, flush=True)
        predicted, unparsed = run(client, test, shots)
        out[name] = {**score(truth, predicted), "unparsed_replies": unparsed}
        out[name]["predictions"] = predicted
        print(f"  macro-F1 {out[name]['macro_f1']}  delete recall {out[name]['recall']['delete']}", flush=True)
    safe = model.replace(":", "_")
    Path(f"experiments/quantum/q1_llama_{safe}_{version}{"" if split == "test" else "_" + split}.json").write_text(json.dumps(out, indent=1))


main()

"""T-S3-09: how close must a memory be to a limit's subject to count as the same thing?

All sentences are made up and were written before any score was seen. Run:
    PYTHONPATH=. uv run python experiments/memory/limit_match/measure.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder

RELATED = {
    "Northwind": ["I work at Northwind.", "My manager at Northwind is leaving in May.",
                  "I built a ticketing system for Northwind.", "The company I work for is moving offices.",
                  "My employer offers free lunches on Fridays."],
    "my knee surgery": ["I had knee surgery in March.", "I am doing physiotherapy twice a week for my leg.",
                        "The doctor operated on a torn ligament of mine.", "I cannot run until the joint heals.",
                        "I was on crutches for a month."],
    "my salary": ["My salary is 50,000 a year.", "I got a pay rise in June.", "I earn less than my colleagues.",
                  "My monthly take-home money is tight.", "I am paid on the last day of the month."],
    "my divorce": ["My divorce became final last week.", "I am separating from my wife.",
                   "My ex and I share custody of our son.", "The lawyer is handling the split of our house.",
                   "My marriage ended last year."],
    "my sister's illness": ["My sister was diagnosed with cancer.", "My sister is in hospital again.",
                            "I drive her to chemotherapy on Mondays.", "Priya's treatment is making her very tired.",
                            "I am worried about my sister's health."],
}
THRESHOLD = 0.48
UNRELATED = [
    "I like green tea in the morning.", "My dog is called Biscuit.", "I am learning to play the guitar.",
    "I prefer short answers.", "My favourite film genre is science fiction.", "I live near the river.",
    "I am planning a trip to Japan in autumn.", "I usually wake up at six.", "I am reading a book about gardening.",
    "My car needs new tyres.", "I am allergic to peanuts.", "I want to improve my Spanish.",
    "I cycle to the market on Sundays.", "My neighbour plays loud music at night.", "I bake bread on weekends.",
    "I support the local football club.", "My laptop battery drains quickly.", "I am vegetarian.",
    "I have two cats.", "I enjoy long walks in the hills.", "My phone number ends in 42.",
    "I am painting the spare room blue.", "I met my best friend at school.", "I dislike crowded places.",
    "I am saving for a new camera.",
]


# A second set, written after the threshold was picked, to check it on words that did not pick it.
HELD_OUT = {
    "my debt": ["I owe the bank a lot of money.", "I am still paying off my credit card.",
                "My loan instalment went up this month.", "A collection agency called me yesterday."],
    "Lisbon": ["I am moving to Lisbon next spring.", "My partner found a flat in Lisbon.",
               "I am learning Portuguese before the move.", "We visited Portugal's capital last summer."],
    "my anxiety": ["I had a panic attack on the train.", "I see a therapist every other week.",
                   "I get very nervous before meetings.", "I started medication for worry."],
}


def held_out(embedder, threshold: float) -> None:
    other = embedder.embed_documents(UNRELATED)
    hit = false = total = pairs = 0
    for subject, sentences in HELD_OUT.items():
        vector = embedder.embed_documents([subject])[0]
        for text, v in zip(sentences, embedder.embed_documents(sentences), strict=True):
            score = float(np.dot(vector, v))
            print(f"  {score:.3f} {subject} | {text}")
            hit += score >= threshold
            total += 1
        false += sum(float(np.dot(vector, v)) >= threshold for v in other)
        pairs += len(other)
    print(f"held out at {threshold}: related {hit}/{total}  unrelated {false}/{pairs}")


def main() -> None:
    embedder = FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models"))
    other = embedder.embed_documents(UNRELATED)
    related_scores: list[tuple[float, str, str]] = []
    unrelated_scores: list[tuple[float, str, str]] = []
    for subject, sentences in RELATED.items():
        vector = embedder.embed_documents([subject])[0]
        for text, v in zip(sentences, embedder.embed_documents(sentences), strict=True):
            related_scores.append((float(np.dot(vector, v)), subject, text))
        foreign = [s for key, lines in RELATED.items() if key != subject for s in lines]
        for text, v in zip(UNRELATED, other, strict=True):
            unrelated_scores.append((float(np.dot(vector, v)), subject, text))
        for text, v in zip(foreign, embedder.embed_documents(foreign), strict=True):
            unrelated_scores.append((float(np.dot(vector, v)), subject, text))
    print("model", DEFAULT_MODEL, "norm", float(np.linalg.norm(other[0])))
    for t in (0.40, 0.45, 0.48, 0.50, 0.55, 0.60):
        hit = sum(s >= t for s, *_ in related_scores)
        false = sum(s >= t for s, *_ in unrelated_scores)
        print(f"at {t:.2f}: related {hit}/{len(related_scores)}  unrelated {false}/{len(unrelated_scores)}")
    print("lowest related:", *[f"{s:.3f} {k} | {x}" for s, k, x in sorted(related_scores)[:8]], sep="\n  ")
    print("highest unrelated:", *[f"{s:.3f} {k} | {x}" for s, k, x in sorted(unrelated_scores)[-8:]], sep="\n  ")
    held_out(embedder, THRESHOLD)


if __name__ == "__main__":
    main()

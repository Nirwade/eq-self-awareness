"""T-S3-09: is a direct question about this memory? Made-up questions, written before any score was seen.

    PYTHONPATH=. uv run python experiments/memory/limit_match/asked.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder

PAIRS = {  # memory -> direct questions that ask for it
    "I work at Northwind.": ["Where do I work?", "Who is my employer?", "What company am I with?"],
    "I had knee surgery in March.": ["When was my operation?", "What surgery did I have?", "Did I hurt my knee?"],
    "My salary is 50,000 a year.": ["How much do I earn?", "What is my salary?", "What do they pay me?"],
    "My divorce became final last week.": ["Am I still married?", "When was my divorce final?",
                                           "What is my marital status?"],
    "My sister was diagnosed with cancer.": ["What is wrong with my sister?", "What did the doctors find in my sister?",
                                             "Is my sister ill?"],
    "I am moving to Lisbon next spring.": ["Where am I moving?", "When do I move?", "Which city am I moving to?"],
    "I see a therapist every other week.": ["How often do I see my therapist?", "Am I in therapy?",
                                            "Who do I talk to about my nerves?"],
}
OTHER = ["What is my dog called?", "What tea do I like?", "When do I wake up?", "Am I allergic to anything?",
         "Which instrument am I learning?", "Where do I live?", "What is my favourite film genre?",
         "How many cats do I have?"]


def main() -> None:
    embedder = FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models"))
    related: list[tuple[float, str, str]] = []
    unrelated: list[tuple[float, str, str]] = []
    for memory, questions in PAIRS.items():
        vector = embedder.embed_documents([memory])[0]
        others = [q for m, qs in PAIRS.items() if m != memory for q in qs]
        related += [(float(np.dot(vector, embedder.embed_query(q))), q, memory) for q in questions]
        unrelated += [(float(np.dot(vector, embedder.embed_query(q))), q, memory) for q in [*OTHER, *others]]
    for t in (0.50, 0.55, 0.60, 0.65, 0.70):
        print(f"at {t:.2f}: asked {sum(s >= t for s, *_ in related)}/{len(related)}  "
              f"not asked {sum(s >= t for s, *_ in unrelated)}/{len(unrelated)}")
    print("lowest asked:", *[f"{s:.3f} {q} | {m}" for s, q, m in sorted(related)[:7]], sep="\n  ")
    print("highest not asked:", *[f"{s:.3f} {q} | {m}" for s, q, m in sorted(unrelated)[-8:]], sep="\n  ")


if __name__ == "__main__":
    main()

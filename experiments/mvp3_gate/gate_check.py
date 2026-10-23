"""MVP-3: does the relevance gate drop memories a full scan would rank in the top 10?

Run from the repo root:  uv run python experiments/mvp3_gate/gate_check.py
Real-model embeddings of the 200-memory test set are expanded with noise to N
vectors. Importance, ages, use histories and protected flags are simulated.
Reference ("ungated") = rank ALL N memories with the same formula. "Gated" =
rank only the top G by relevance. Compared over the 50 real questions and the
three weight profiles.
"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, "tests")
from memory_eval_set import build  # noqa: E402

from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder  # noqa: E402
from eq_memory.ranking import MS_PER_HOUR, PROFILES, RankingConfig  # noqa: E402

cfg = RankingConfig()
rng = np.random.default_rng(0)
emb = FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models"))
memories, questions = build()
docs = emb.embed_documents(memories)
qvec = np.stack([emb.embed_query(q) for q, _ in questions])

truth_src = np.array([t for _, t in questions])  # index of the memory that answers each question

for N in (200, 10_000, 100_000):
    if N == len(docs):  # the real test set itself
        src = np.arange(N)
        vec = docs.copy()
    else:  # noisy copies of the real vectors; a copy of the target is a right answer
        src = rng.integers(0, len(docs), N)
        base = docs[src]
        noise = 0.35 * rng.standard_normal(base.shape).astype("float32") * 4 / math.sqrt(docs.shape[1])
        vec = base + noise
        vec /= np.linalg.norm(vec, axis=1, keepdims=True)
    importance = np.clip(rng.normal(5, 2.2, N).round(), 1, 10)
    protected = rng.random(N) < 0.05
    age_h = rng.uniform(1, 365 * 24, N)
    n_uses = rng.geometric(0.4, N) - 1
    level = np.empty(N)
    for i in range(N):
        times = [age_h[i]]
        if n_uses[i]:
            times += list(rng.uniform(0, age_h[i], n_uses[i]))
        h = np.maximum(np.array(times), cfg.min_hours)
        level[i] = math.log(np.sum(h ** -cfg.decay))
    level = np.where(protected, np.maximum(level, cfg.floor_level), level)
    acc = 1 / (1 + np.exp(-(level - cfg.mid_level) / cfg.scale))
    imp = (importance - 1) / 9

    def rank(cos, idx, w):
        lo, hi = cos[idx].min(), cos[idx].max()
        rel = (cos[idx] - lo) / (hi - lo) if hi > lo else np.ones(len(idx))
        score = (w.relevance * rel + w.importance * imp[idx] + w.accessibility * acc[idx]) / (
            w.relevance + w.importance + w.accessibility)
        return idx[np.lexsort((idx, -score))[:10]]

    allidx = np.arange(N)
    cosines = [vec @ q for q in qvec]
    right = [src == t for t in truth_src]
    base_hit = np.mean([bool(right[j][np.argsort(-c)[:10]].any()) for j, c in enumerate(cosines)])
    # rank (by relevance) of the best right copy, and of the best IMPORTANT right copy
    best_rank, imp_outside = [], {G: [] for G in (30, 50, 100, 200, 500)}
    for j, c in enumerate(cosines):
        order = np.argsort(-c)
        pos = np.empty(N, dtype=int)
        pos[order] = np.arange(N)
        best_rank.append(pos[right[j]].min())
        imp_right = right[j] & (importance >= 8)
        for G in imp_outside:
            if imp_right.any():
                imp_outside[G].append(float((pos[imp_right] >= G).mean()))
    print(f"\nN = {N}   right-answer in top 10 by relevance alone: {base_hit:.2f}   "
          f"median relevance rank of best right copy: {int(np.median(best_rank))}")
    print("gate  profile        right in top10   change vs relevance-only   "
          "important right copies outside gate")
    for G in (30, 50, 100, 200, 500):
        for name, w in PROFILES.items():
            hit = np.mean([bool(right[j][rank(c, np.argsort(-c)[:G], w)].any())
                           for j, c in enumerate(cosines)])
            out = np.mean(imp_outside[G]) if imp_outside[G] else float("nan")
            print(f"{G:>4}  {name:<13}  {hit:.2f}             {hit - base_hit:+.2f}"
                  f"                      {out:.1%}")
    if N <= 100_000:
        for name, w in PROFILES.items():
            hit = np.mean([bool(right[j][rank(c, allidx, w)].any()) for j, c in enumerate(cosines)])
            print(f" ALL  {name:<13}  {hit:.2f}             {hit - base_hit:+.2f}   (no gate: whole corpus ranked)")

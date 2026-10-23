"""MVP-3: which ranking formula keeps relevance in charge?

Compares formulas on the 50 real questions, over simulated importance, ages and
use histories (random, so they carry no information about the right answer: the
hardest case for adding them). Metrics are measured against relevance-only
ranking: right answer in top 10, and precision@10 (share of the top 10 that are
the right memory or a copy of it).
Run:  uv run python experiments/mvp3_gate/design_check.py
"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, "tests")
from memory_eval_set import build  # noqa: E402

from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder  # noqa: E402
from eq_memory.ranking import RankingConfig  # noqa: E402

cfg = RankingConfig()
emb = FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models"))
memories, questions = build()
docs = emb.embed_documents(memories)
qvec = np.stack([emb.embed_query(q) for q, _ in questions])
truth = np.array([t for _, t in questions])

PROFILES = {
    "default": (1, 1, 1), "goal": (1, 2, 0.5), "recent": (1, 0.5, 2),
}
LOW = {  # relevance-dominant versions of the same three profiles
    "default": (0.6, 0.2, 0.2), "goal": (0.4, 0.4, 0.2), "recent": (0.4, 0.2, 0.4),
}


def simulate(N, rng):
    if N == len(docs):
        src, vec = np.arange(N), docs.copy()
    else:
        src = np.concatenate([np.arange(len(docs)), rng.integers(0, len(docs), N - len(docs))])
        base = docs[src]
        noise = 0.35 * rng.standard_normal(base.shape).astype("float32") * 4 / math.sqrt(docs.shape[1])
        vec = base + noise * (src_is_copy := (np.arange(N) >= len(docs)))[:, None]
        vec /= np.linalg.norm(vec, axis=1, keepdims=True)
    importance = np.clip(rng.normal(5, 2.2, N).round(), 1, 10)
    protected = rng.random(N) < 0.05
    age = rng.uniform(1, 365 * 24, N)
    k = rng.geometric(0.4, N) - 1
    uses = rng.uniform(0, 1, (N, 8)) * age[:, None]
    mask = np.arange(8)[None, :] < np.minimum(k, 8)[:, None]
    total = np.maximum(age, cfg.min_hours) ** -cfg.decay + (
        np.maximum(uses, cfg.min_hours) ** -cfg.decay * mask).sum(axis=1)
    level = np.log(total)
    level = np.where(protected, np.maximum(level, cfg.floor_level), level)
    acc = 1 / (1 + np.exp(-(level - cfg.mid_level) / cfg.scale))
    return src, vec, (importance - 1) / 9, acc


def top10(score, idx, extra):
    return idx[np.lexsort((idx, -score))[:10]]


def designs(cos, imp, acc, name):
    """Yield (design name, top-10 index array)."""
    order = np.argsort(-cos)
    for G in (100,):
        idx = order[:G]
        lo, hi = cos[idx].min(), cos[idx].max()
        rel = (cos[idx] - lo) / (hi - lo)
        w = PROFILES[name]
        s = (w[0] * rel + w[1] * imp[idx] + w[2] * acc[idx]) / sum(w)
        yield "A equal weights, gate 100", top10(s, idx, None)
        w = LOW[name]
        s = (w[0] * rel + w[1] * imp[idx] + w[2] * acc[idx]) / sum(w)
        yield "B relevance-heavy weights, gate 100", top10(s, idx, None)
        # C: relevance multiplies; importance and accessibility adjust by at most +-30%
        wi, wa = PROFILES[name][1], PROFILES[name][2]
        boost = (wi * imp[idx] + wa * acc[idx]) / (wi + wa)
        yield "C relevance x (0.7 + 0.3 boost), gate 100", top10(rel * (0.7 + 0.3 * boost), idx, None)
    for delta in (0.05, 0.10):
        idx = order[:100]
        idx = idx[cos[idx] >= cos[order[0]] - delta]
        relm = np.clip(1 - (cos[order[0]] - cos[idx]) / delta, 0, 1)
        w = PROFILES[name]
        s = (w[0] * relm + w[1] * imp[idx] + w[2] * acc[idx]) / sum(w)
        yield f"D margin {delta:.2f} from best, equal weights", top10(s, idx, None)
        w = LOW[name]
        s = (w[0] * relm + w[1] * imp[idx] + w[2] * acc[idx]) / sum(w)
        yield f"E margin {delta:.2f}, relevance-heavy", top10(s, idx, None)


if len(sys.argv) > 1 and sys.argv[1] == "gate":
    # Design C only: how does the gate size matter?
    for N in (2000, 20000):
        res: dict[tuple[int, str], list[tuple[bool, float]]] = {}
        base = []
        for seed in range(5):
            rng = np.random.default_rng(seed)
            src, vec, imp, acc = simulate(N, rng)
            for j, q in enumerate(qvec):
                cos = vec @ q
                right = src == truth[j]
                base.append(right[np.argsort(-cos)[:10]].any())
                order = np.argsort(-cos)
                for G in (20, 50, 100, 200, 500, 2000):
                    idx = order[:G]
                    lo, hi = cos[idx].min(), cos[idx].max()
                    rel = (cos[idx] - lo) / (hi - lo)
                    for pname, (_, wi, wa) in PROFILES.items():
                        boost = (wi * imp[idx] + wa * acc[idx]) / (wi + wa)
                        top = top10(rel * (0.7 + 0.3 * boost), idx, None)
                        res.setdefault((G, pname), []).append(right[top].any())
        bh = np.mean(base)
        print(f"\nN = {N}: relevance only {bh:.2f}")
        for (G, pname), v in res.items():
            print(f"  gate {G:>4} [{pname:<7}] right in top10 {np.mean(v):.2f} ({np.mean(v) - bh:+.2f})")
    sys.exit()

for N in (200, 2000, 20000):
    results: dict[str, list[tuple[float, float]]] = {}
    base_hit, base_prec = [], []
    for seed in range(5):
        rng = np.random.default_rng(seed)
        src, vec, imp, acc = simulate(N, rng)
        for j, q in enumerate(qvec):
            cos = vec @ q
            right = src == truth[j]
            rel_top = np.argsort(-cos)[:10]
            base_hit.append(right[rel_top].any())
            base_prec.append(right[rel_top].mean())
            for pname in PROFILES:
                for dname, top in designs(cos, imp, acc, pname):
                    key = f"{dname} [{pname}]"
                    results.setdefault(key, []).append((right[top].any(), right[top].mean()))
    bh, bp = np.mean(base_hit), np.mean(base_prec)
    print(f"\nN = {N}: relevance only: right in top10 {bh:.2f}, precision@10 {bp:.2f}")
    for key, vals in results.items():
        h = np.mean([v[0] for v in vals])
        p = np.mean([v[1] for v in vals])
        print(f"  {key:<62} hit {h:.2f} ({h - bh:+.2f})  precision {p:.2f} ({p - bp:+.2f})")

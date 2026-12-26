"""EXP-03: invented timelines and the promotion rules compared (see PLAN.md). No database, no model."""

from __future__ import annotations

import random
import statistics
from dataclasses import dataclass
from datetime import date

from eq_person.model import (
    DEMOTE_BELOW,
    EVOLVING_CONFIDENCE,
    Layer,
    Polarity,
    SourceType,
    confidence,
    evidence_weight,
    three_days_within_window,
)

HORIZON = 90
FIRST_DAY = date(2027, 1, 1).toordinal()
SOURCES = (SourceType.USER_STATED, SourceType.OBSERVED, SourceType.AI_INFERRED)
SOURCE_SHARE = (0.5, 0.3, 0.2)
MAIN_TYPES = ("bad_week", "habit", "fading")
SENSITIVITY_TYPES = ("bad_week_quiet", "habit_sparse")


@dataclass(frozen=True)
class Evidence:
    day: int
    polarity: Polarity
    source: SourceType


@dataclass(frozen=True)
class Rule:
    name: str
    days: int = 3  # distinct supporting days needed
    beta: bool = True  # also needs confidence, and closes a claim below 0.4
    span: int | None = None  # widened rule: first and last supporting day this far apart (instead of 14-day window)
    promotes: bool = True


CARD_RULES = (Rule("none", promotes=False), Rule("days2", 2, False), Rule("days3", 3, False), Rule("days5", 5, False),
              Rule("beta", 3, True))
WIDENED_RULES = tuple(Rule(f"beta_d{d}_s{s}", d, True, s) for d in (3, 4, 5) for s in (14, 21, 28))


def timeline(kind: str, rng: random.Random) -> list[Evidence]:
    """One invented 90-day history of evidence for a state."""
    out: list[Evidence] = []
    start, length = rng.randint(0, 45), rng.randint(5, 10)
    chance = rng.uniform(0.10, 0.20) if kind == "habit_sparse" else rng.uniform(0.20, 0.60)
    for day in range(HORIZON):
        if kind in ("bad_week", "bad_week_quiet"):
            support = 0.70 if start <= day < start + length else 0.02
            against = 0.15 if day >= start + length and kind == "bad_week" else 0.0
        elif kind == "fading" and day >= 45:
            support, against = 0.02, 0.15
        elif kind in ("habit", "habit_sparse", "fading"):
            support, against = chance, 0.05
        else:
            raise ValueError(kind)
        if rng.random() < support:
            out.append(Evidence(day, Polarity.SUPPORT, rng.choices(SOURCES, SOURCE_SHARE)[0]))
        elif rng.random() < against:
            out.append(Evidence(day, Polarity.CONTRADICT, rng.choices(SOURCES, SOURCE_SHARE)[0]))
    return out


@dataclass(frozen=True)
class Outcome:
    promoted_day: int | None  # first day any claim was promoted
    detect_days: int | None  # days from that claim's first support to its promotion
    closed_after_promotion: bool


def _enough_days(rule: Rule, days: set[int]) -> bool:
    if rule.span is not None:
        return len(days) >= rule.days and max(days) - min(days) >= rule.span
    if rule.days == 3:
        return three_days_within_window([date.fromordinal(FIRST_DAY + d).isoformat() for d in days])
    ordered = sorted(days)
    return any(ordered[i + rule.days - 1] - ordered[i] <= 14 for i in range(len(ordered) - rule.days + 1))


def run(events: list[Evidence], rule: Rule) -> Outcome:
    """Feed one timeline to a rule, the way `PersonModel._record` does: one count per source, direction and day."""
    promoted_day = detect = None
    closed = False
    claim: dict | None = None
    for e in events:
        if claim is None:
            if e.polarity is Polarity.CONTRADICT:
                continue  # there is nothing to contradict
            claim = {"alpha": 1.0, "beta": 1.0, "counted": set(), "days": set(), "promoted": False, "first": e.day}
        key = (e.source, e.polarity, e.day)
        if key not in claim["counted"]:
            claim["counted"].add(key)
            weight = evidence_weight(e.source, e.polarity, Layer.CURRENT)
            claim["alpha" if e.polarity is Polarity.SUPPORT else "beta"] += weight
        if e.polarity is Polarity.SUPPORT:
            claim["days"].add(e.day)
        conf = confidence(claim["alpha"], claim["beta"])
        if rule.beta and conf < DEMOTE_BELOW:
            closed = closed or claim["promoted"]
            claim = None
            continue
        if (rule.promotes and not claim["promoted"] and claim["days"] and _enough_days(rule, claim["days"])
                and (not rule.beta or conf >= EVOLVING_CONFIDENCE)):
            claim["promoted"] = True
            if promoted_day is None:
                promoted_day, detect = e.day, e.day - claim["first"]
    return Outcome(promoted_day, detect, closed)


def timelines(kind: str, seed: int, count: int) -> list[list[Evidence]]:
    rng = random.Random(f"exp03:{kind}:{seed}")
    return [timeline(kind, rng) for _ in range(count)]


def rate(flags: list[bool], seed: int = 0, resamples: int = 2000) -> dict:
    """A share with its 95% bootstrap interval over timelines."""
    if not flags:
        return {"rate": None, "low": None, "high": None, "n": 0}
    rng = random.Random(seed)
    n, hits = len(flags), sum(flags)
    share = hits / n
    boot = sorted(sum(rng.random() < share for _ in range(n)) / n for _ in range(resamples))
    return {"rate": share, "low": boot[int(0.025 * resamples)], "high": boot[int(0.975 * resamples)], "n": n}


def measure(rule: Rule, seeds: tuple[int, ...], count: int = 200) -> dict:
    result: dict = {}
    for kind in MAIN_TYPES + SENSITIVITY_TYPES:
        outcomes = [run(t, rule) for seed in seeds for t in timelines(kind, seed, count)]
        promoted = [o for o in outcomes if o.promoted_day is not None]
        result[kind] = {
            "promoted": rate([o.promoted_day is not None for o in outcomes]),
            "closed_after_promotion": rate([o.closed_after_promotion for o in promoted]),
            "median_days_to_detect": statistics.median(o.detect_days for o in promoted) if promoted else None,
        }
    false_promotion = result["bad_week"]["promoted"]["rate"]
    recall = result["habit"]["promoted"]["rate"]
    result["passes"] = false_promotion <= 0.02 and recall >= 0.80
    return result

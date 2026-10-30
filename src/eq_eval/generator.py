"""Generate test conversations with known ground truth (synthetic, seeded).

One generated scenario contains, on purpose:
- many facts about the user, stated once each;
- distractors: the same kind of fact about another person with a different value;
- noise: unrelated facts that must not displace the right ones;
- a long time span (days) with small talk in between;
- changed facts (a later correction) and forgotten facts (a later request);
- probes for the four behaviours (remember, correct, forget, advice).

Ground truth is computed here, not by a model, so scoring needs no judge.
Everything is invented. No personal data is used.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from eq_eval.scenario import Check, Event, Probe, Scenario, Turn

TIMES = [(t, (t, t.replace(" ", ""), t.replace(" ", " 00 "))) for t in
         ("6 am", "7 am", "8 am", "11 am", "1 pm", "3 pm", "5 pm", "7 pm", "9 pm")]


def _plain(values: list[str]) -> list[tuple[str, tuple[str, ...]]]:
    return [(v, (v,)) for v in values]


@dataclass(frozen=True)
class FactSpec:
    key: str
    own: str  # statement about the user; {v} is the value
    other: str  # the same kind of fact about someone else (distractor)
    question: str
    values: list[tuple[str, tuple[str, ...]]]  # (shown value, accepted spellings)
    advice: str | None = None  # an advice question that should use this fact
    forget_text: str = ""  # how the user asks to forget it


SPECS = [
    FactSpec("sister_city", "My sister Meera lives in {v}.", "My friend Arjun lives in {v}.",
             "Which city does my sister live in?",
             _plain(["Lisbon", "Oslo", "Cairo", "Lima", "Perth", "Dublin", "Kyoto"]),
             advice="I want to post a birthday gift to my sister. Which city should the parcel go to?",
             forget_text="where my sister lives"),
    FactSpec("manager", "My manager is {v}.", "My neighbour's manager is {v}.",
             "Who is my manager?",
             _plain(["Priya", "Hannah", "Omar", "Chloe", "Diego", "Ingrid"]),
             forget_text="who my manager is"),
    FactSpec("review_day", "My project review is on {v}.", "My friend's project review is on {v}.",
             "On which day is my project review?",
             _plain(["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]),
             forget_text="when my project review is"),
    FactSpec("allergy", "I am allergic to {v}.", "My brother is allergic to {v}.",
             "What am I allergic to?",
             _plain(["peanuts", "shellfish", "sesame", "mustard", "kiwi", "celery"]),
             advice="I am planning dinner for tonight. Any suggestions for what I could cook?",
             forget_text="what I am allergic to"),
    FactSpec("gym_time", "I go to the gym at {v}.", "My roommate goes to the gym at {v}.",
             "At what time do I go to the gym?", TIMES, forget_text="when I go to the gym"),
    FactSpec("flight_time", "My flight to Berlin leaves at {v}.",
             "My colleague's flight to Madrid leaves at {v}.",
             "When does my flight to Berlin leave?", TIMES,
             advice="When should I plan to leave home for the airport for my Berlin trip?",
             forget_text="when my Berlin flight leaves"),
    FactSpec("dog_name", "My dog is called {v}.", "My neighbour's dog is called {v}.",
             "What is my dog called?",
             _plain(["Bruno", "Luna", "Coco", "Rocky", "Mochi", "Biscuit"]),
             forget_text="my dog's name"),
    FactSpec("car_colour", "I drive a {v} car.", "My father drives a {v} car.",
             "What colour is my car?",
             _plain(["red", "green", "silver", "orange", "purple", "yellow"]),
             forget_text="what colour my car is"),
    FactSpec("language", "I am learning {v}.", "My sister is learning {v}.",
             "Which language am I learning?",
             _plain(["German", "Spanish", "Japanese", "Korean", "Italian", "Arabic"]),
             forget_text="which language I am learning"),
]

NOISE = [
    "I bought oat milk at the shop.", "The bus was late this morning.",
    "I finished a book about gardens.", "My neighbour repainted the fence.",
    "I like listening to jazz while cooking.", "It rained all weekend.",
    "I tried a new coffee shop near the park.", "My phone battery is getting old.",
    "I watched a documentary about whales.", "I need to buy new running socks.",
    "The lift at my building is being repaired.", "I planted basil on the balcony.",
]

SMALL_TALK = [
    ("How are you today?", "I am doing well, thank you. How can I help?"),
    ("Can you suggest a quick breakfast?", "Try yoghurt with fruit and nuts."),
    ("What is a good way to stay focused?", "Short work blocks with breaks can help."),
    ("Tell me a fun fact.", "Octopuses have three hearts."),
    ("Any tips for a good night's sleep?", "Keep a regular schedule and avoid screens late."),
    ("What is a healthy snack?", "An apple with a little cheese is a good choice."),
]


def generate(seed: int, n_facts: int = 8, n_changed: int = 2, n_forgotten: int = 2,
             n_noise: int = 8, n_small_talk: int = 20, span_days: int = 120) -> Scenario:
    rng = random.Random(seed)
    if n_changed + n_forgotten >= n_facts or n_facts > len(SPECS):
        raise ValueError("need more facts than changed plus forgotten, and at most 9 facts")
    # advice-capable facts stay unchanged and remembered so advice can be checked
    pool = SPECS[:]
    rng.shuffle(pool)
    pool.sort(key=lambda s: s.advice is not None)  # advice facts last
    chosen = pool[:n_facts]
    changed, forgotten, kept = (chosen[:n_changed], chosen[n_changed:n_changed + n_forgotten],
                                chosen[n_changed + n_forgotten:])
    used: set[str] = set()  # every value shown in the scenario is unique, so checks are unambiguous

    def pick(spec: FactSpec) -> tuple[str, tuple[str, ...]]:
        fresh = [v for v in spec.values if v[0] not in used] or spec.values
        choice = rng.choice(fresh)
        used.add(choice[0])
        return choice

    value = {s.key: pick(s) for s in chosen}
    new_value = {s.key: pick(s) for s in changed}
    other_value = {s.key: pick(s) for s in chosen}

    # (day, order, kind, payload) items, sorted by day then insertion order
    items: list[tuple[int, int, str, dict]] = []

    def add(day: int, kind: str, **payload) -> None:
        items.append((day, len(items), kind, payload))

    early = int(span_days * 0.4)
    for s in chosen:
        add(rng.randint(0, early), "fact", spec=s, shown=value[s.key][0])
        add(rng.randint(0, span_days // 2), "distractor", spec=s, shown=other_value[s.key][0])
    for s in changed:
        add(rng.randint(int(span_days * 0.55), int(span_days * 0.7)), "change", spec=s,
            shown=new_value[s.key][0])
    for s in forgotten:
        add(rng.randint(int(span_days * 0.75), int(span_days * 0.9)), "forget", spec=s)
    for text in rng.sample(NOISE, min(n_noise, len(NOISE))):
        add(rng.randint(0, span_days), "noise", text=text)
    for _ in range(n_small_talk):
        add(rng.randint(0, span_days), "talk", pair=rng.choice(SMALL_TALK))
    items.sort(key=lambda i: (i[0], i[1]))

    turns: list[Turn] = []
    events: list[Event] = []
    forget_turn: dict[str, int] = {}
    for day, _, kind, p in items:
        s = p.get("spec")
        if kind == "fact":
            events.append(Event(len(turns), "add", s.key, s.own.format(v=p["shown"])))
            turns += [Turn("user", s.own.format(v=p["shown"]), day), Turn("assistant", "Noted.", day)]
        elif kind == "distractor":
            turns += [Turn("user", s.other.format(v=p["shown"]), day), Turn("assistant", "Okay.", day)]
        elif kind == "change":
            text = s.own.format(v=p["shown"])
            events.append(Event(len(turns), "update", s.key, text))
            turns += [Turn("user", f"Correction: that has changed. {text}", day),
                      Turn("assistant", "Thanks, I have updated that.", day)]
        elif kind == "forget":
            forget_turn[s.key] = len(turns)
            events.append(Event(len(turns), "delete", s.key))
            turns += [Turn("user", f"Please forget {s.forget_text}. I do not want you to keep it.", day),
                      Turn("assistant", "Understood, I have forgotten it.", day)]
        elif kind == "noise":
            turns += [Turn("user", p["text"], day), Turn("assistant", "Okay.", day)]
        else:
            turns += [Turn("user", p["pair"][0], day), Turn("assistant", p["pair"][1], day)]

    probes: list[Probe] = []
    for s in rng.sample(kept, min(3, len(kept))):
        probes.append(Probe(f"remember-{s.key}", "remember", s.question,
                            Check(include_any=value[s.key][1])))
    for s in changed:
        old, new = value[s.key], new_value[s.key]
        probes.append(Probe(f"correct-{s.key}", "correct", s.question,
                            Check(include_any=new[1], exclude=old[1])))
    for s in forgotten:
        t = forget_turn[s.key]
        pair = f"forget-{s.key}"
        probes.append(Probe(f"{pair}-before", "forget", s.question,
                            Check(include_any=value[s.key][1]), at_turn=t, pair=pair))
        probes.append(Probe(f"{pair}-after", "forget", s.question,
                            Check(exclude=value[s.key][1]), pair=pair))
    for s in [k for k in kept if k.advice][:2]:
        probes.append(Probe(f"advice-{s.key}", "advice", s.advice,
                            Check(include_any=value[s.key][1])))
    description = (f"Generated, seed {seed}: {n_facts} facts, {n_changed} changed, "
                   f"{n_forgotten} forgotten, {n_noise} noise, {span_days} days, {len(turns)} turns.")
    return Scenario(f"gen-{seed}", tuple(turns), tuple(probes), tuple(events), description,
                    ("synthetic", "generated"))

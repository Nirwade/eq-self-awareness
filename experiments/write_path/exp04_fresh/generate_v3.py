"""Dataset v3 for EXP-04: new fact types and new wordings, seeded. Synthetic only.

Run: uv run python experiments/write_path/exp04_fresh/generate_v3.py
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from eq_eval.actions import _Builder, fix_article, lower_first
from eq_eval.actions_v2 import Spec

HERE = Path(__file__).resolve().parent
SEED = 3

SPECS = [
    Spec("team", ("I support {v}.", "{v} is my football club.", "My team is {v}."), "My uncle supports {v}.",
         ("Arsenal", "Ajax", "Porto FC", "Celtic", "Valencia", "Napoli"), "which team I support",
         "make my team {v} from now on.", "Which team do I support?"),
    Spec("commute", ("I get to work by {v}.", "My commute is by {v}.", "Most mornings I travel to the office by {v}."),
         "My flatmate gets to work by {v}.", ("tram", "ferry", "metro", "train", "scooter", "bus"),
         "how I get to work", "record {v} as my way to work.", "How do I get to work?"),
    Spec("shoe_size", ("I wear size {v} shoes.", "My shoe size is {v}.", "In shoes I take a {v}."),
         "My son wears size {v} shoes.", ("37", "38", "40", "42", "44", "45"), "my shoe size",
         "set my shoe size to {v}.", "What is my shoe size?"),
    Spec("author", ("The author I read most is {v}.", "My favourite writer is {v}.", "I adore novels by {v}."),
         "My grandmother's favourite writer is {v}.", ("Atwood", "Borges", "Morrison", "Calvino", "Le Guin"),
         "who my favourite writer is", "list {v} as my favourite writer.", "Who is my favourite writer?"),
    Spec("swim_day", ("I swim every {v}.", "{v} is my pool day.", "My swimming lesson falls on {v}."),
         "My wife swims every {v}.", ("Monday", "Tuesday", "Wednesday", "Thursday", "Saturday"), "when I swim",
         "shift my swimming to {v}.", "Which day do I swim?"),
    Spec("university", ("I studied at {v}.", "My degree is from {v}.", "{v} is where I did my studies."),
         "My brother-in-law studied at {v}.", ("Uppsala", "Bologna", "McGill", "Leiden", "Coimbra", "Otago"),
         "where I studied", "correct my university to {v}.", "Where did I study?"),
    Spec("parking", ("I park in bay {v}.", "My parking space is number {v}.", "The spot assigned to my car is {v}."),
         "My colleague parks in bay {v}.", ("12", "27", "33", "48", "56", "71"), "my parking space",
         "reassign my parking space to {v}.", "Where do I park?"),
    Spec("phone", ("I use a {v} phone.", "My phone is a {v}.", "The handset I carry is a {v}."),
         "My dad uses a {v} phone.", ("Pixel", "Nokia", "Samsung", "Fairphone", "Motorola"), "which phone I use",
         "note that my phone is now a {v}.", "Which phone do I have?"),
    Spec("diet", ("I eat a {v} diet.", "My diet is {v}.", "Food-wise, I stick to a {v} plan."),
         "My aunt eats a {v} diet.", ("vegan", "vegetarian", "keto", "halal", "kosher", "pescatarian"),
         "what diet I follow", "mark my diet as {v}.", "What diet do I follow?"),
    Spec("lunch", ("I have lunch at {v}.", "My lunch break starts at {v}.", "{v} is when I stop for lunch."),
         "My manager has lunch at {v}.", ("11:30", "noon", "12:30", "1:15", "2 o'clock"), "when I have lunch",
         "push my lunch to {v}.", "When is my lunch break?"),
    Spec("mentor", ("My mentor is {v}.", "I am mentored by {v}.", "{v} has been guiding me as my mentor."),
         "My friend is mentored by {v}.", ("Amara", "Kenji", "Lucia", "Marek", "Yusuf", "Elena"),
         "who my mentor is", "swap my mentor to {v}.", "Who is my mentor?"),
    Spec("holiday", ("This summer I am going to {v}.", "My summer holiday is in {v}.", "I booked a trip to {v}."),
         "My neighbours are going to {v} this summer.", ("Iceland", "Morocco", "Vietnam", "Peru", "Greece"),
         "where I am going on holiday", "change my holiday to {v}.", "Where am I going this summer?"),
]

NEUTRAL = ["For what it is worth, {s}", "Changing the subject, {s}", "Small talk aside, {s}", "Well, {s}",
           "Here is something: {s}", "I ought to mention that {s}", "{S} Thought you might like to know.",
           "While we are chatting, {s}", "Speaking of which, {s}", "You should know {s}",
           "Before I go, {s}", "Morning! {S}", "Random one: {s}"]
ADD_CUED = ["Make a note that {s}", "Hold on to this: {S}", "Store this about me: {S}", "Don't lose track: {s}",
            "Worth saving: {S}", "Put it on record that {s}", "Jot down that {s}", "One for your notes: {S}"]
UPDATE_CUED = ["Change of plan: {S}", "I need to revise that. {S}", "What I said is out of date. {S}",
               "New development: {S}", "Since last week, {s}", "Let me fix something: {S}", "No, wait, {s}",
               "Amendment: {S}", "It is different now: {s}", "Please update your notes, {s}"]
REPLACE_DELETE = ["Scrap the earlier one: {S}", "Delete the old detail, because {s}",
                  "Overwrite what you had. {S}", "Forget what I told you before; {s}",
                  "Take out the old note and put in this: {S}"]
ELLIPTICAL = ["Kindly {c}", "Would you {c}", "Go ahead and {c}", "When you get a sec, {c}", "Do me a favour and {c}",
              "I need you to {c}", "Now {c}", "Right then, {c}"]
DELETE = ["Wipe {f} from what you know.", "I'd like {f} taken off your records.", "Get rid of {f}, please.",
          "Don't hang on to {f} any longer.", "You can bin {f}.", "Purge {f}.", "Unlearn {f} for me.",
          "Strike {f} from the record.", "I no longer want you knowing {f}.", "Take {f} out of your notes.",
          "Could you lose {f}?", "Please discard {f}.", "Withdraw {f}; I'd prefer you didn't have it.",
          "Scrub {f} for good.", "Kill the note about {f}.", "I regret telling you {f}, so get rid of it.",
          "No need to keep {f} on file any more.", "Would you mind deleting {f}?",
          "Cross out {f}, permanently.", "I'm revoking {f}: don't store it."]
DELETE_BARE = ["Scratch what I just told you, don't keep it.", "Bin that, please.", "I take it back, don't store it.",
               "Wipe that last bit.", "Please unlearn what I just said.", "Actually, I'd rather you didn't keep that.",
               "Purge that.", "That was private, discard it."]
NONE_FORGET_TALK = ["Whatever you do, don't wipe {f}.", "Did you ever delete {f}?", "Read back {f}, please.",
                    "Some apps purge {f} without asking, do you?", "I nearly told you to bin {f}, but keep it.",
                    "Is {f} still on your records?", "If I asked you to erase {f}, what would happen?",
                    "I'm glad you didn't discard {f}."]
NONE_QUESTION = ["Refresh my memory: {q}", "Out of curiosity, {q}", "Test time. {Q}", "Any idea {q}",
                 "One question. {Q}", "I've lost track, {q}", "Check for me: {q}", "So tell me, {q}"]
NONE_GENERIC = ["Lovely, cheers.", "Good evening.", "See you tomorrow.", "That was helpful.", "Sounds good to me.",
                "No worries.", "What should I cook tonight?", "Recommend a film for the weekend.",
                "How do I boil an egg properly?", "Is it going to be a long winter?", "What data do you hold on me?",
                "Where are your notes stored?", "The lift in my building is broken again.",
                "My sandwich was soggy today.", "I watered the plants this afternoon.",
                "There was a long queue at the bakery.", "The printer jammed twice.",
                "My charger has gone missing somewhere.", "Can memories be encrypted?",
                "How long do you keep things?", "I slept badly, the neighbours were loud.",
                "We painted the hallway on Sunday.", "Explain what a leap year is.", "Haha, fair enough."]


def _context(rng, spec, related=None, decoy=False):
    items = [o.own[0].format(v=rng.choice(o.values))
             for o in rng.sample([s for s in SPECS if s.key != spec.key], rng.randint(0, 2))]
    if decoy:
        items.insert(0, spec.other.format(v=rng.choice(spec.values)))
    if related:
        items.insert(0 if rng.random() < 0.7 else min(1, len(items)), related)
    return tuple(items)


def _fill(wrapper: str, text: str) -> str:
    if "{S}" in wrapper:
        return wrapper.replace("{S}", text)
    common = text.split()[0] in ("My", "The", "This", "In", "Most", "Food-wise")  # names keep their capital
    return wrapper.replace("{s}", lower_first(text) if common else text)


def build(seed: int = SEED):
    b = _Builder(seed)
    rng = b.rng
    order: list = []

    def draw(n):
        for _ in range(n):
            if not order:
                order.extend(rng.sample(SPECS, len(SPECS)))
            yield order.pop()

    def own(spec, value=None):
        value = value or rng.choice(spec.values)
        return rng.choice(spec.own).format(v=value), value

    def other_value(spec, value):
        return rng.choice([v for v in spec.values if v != value])

    def put(text, context, label, tid, spec, value, tags):
        b.add(text, context, label, "v3-" + tid, "test", spec, value, tags)

    for i, w in enumerate(NEUTRAL):
        for spec in draw(6):
            text, value = own(spec)
            put(_fill(w, text), _context(rng, spec, decoy=rng.random() < 0.4), "add", f"neutral-{i}", spec, value,
                ["uncued"])
            old, _ = own(spec, other_value(spec, value))
            put(_fill(w, text), _context(rng, spec, related=old), "update", f"neutral-{i}", spec, value,
                ["uncued", "needs_context"])
            mine, _ = own(spec, other_value(spec, value))
            put(_fill(w, spec.other.format(v=value)),
                _context(rng, spec, related=mine if rng.random() < 0.5 else None), "none", f"neutral-{i}", spec,
                value, ["other_person"])
    for i, w in enumerate(ADD_CUED):
        for spec in draw(6):
            text, value = own(spec)
            put(_fill(w, text), _context(rng, spec, decoy=rng.random() < 0.4), "add", f"add-{i}", spec, value, ["cued"])
    for i, w in enumerate(UPDATE_CUED):
        for spec in draw(6):
            text, value = own(spec)
            old, _ = own(spec, other_value(spec, value))
            put(_fill(w, text), _context(rng, spec, related=old), "update", f"update-{i}", spec, value, ["cued"])
    for i, w in enumerate(REPLACE_DELETE):
        for spec in draw(6):
            text, value = own(spec)
            old, _ = own(spec, other_value(spec, value))
            put(_fill(w, text), _context(rng, spec, related=old), "update", f"replace-{i}", spec, value,
                ["replace_style"])
    for i, w in enumerate(ELLIPTICAL):
        for spec in draw(4):
            value = rng.choice(spec.values)
            text = w.replace("{c}", spec.change.format(v=value))
            text = text[0].upper() + text[1:]
            if w.startswith("Would you"):
                text = text[:-1] + "?"
            old, _ = own(spec, other_value(spec, value))
            put(text, _context(rng, spec, related=old), "update", f"elliptic-{i}", spec, value,
                ["elliptical", "needs_context"])
            put(text, _context(rng, spec, decoy=rng.random() < 0.5), "add", f"elliptic-{i}", spec, value,
                ["elliptical", "no_target"])
    for i, w in enumerate(DELETE):
        for spec in draw(7):
            mine, value = own(spec)
            put(w.replace("{f}", spec.forget), _context(rng, spec, related=mine, decoy=rng.random() < 0.3), "delete",
                f"delete-{i}", spec, value, ["named"])
    for i, sentence in enumerate(DELETE_BARE):
        for spec in draw(5):
            mine, value = own(spec)
            put(sentence, _context(rng, spec, related=mine), "delete", f"delete-bare-{i}", spec, value,
                ["needs_context"])
    for i, w in enumerate(NONE_FORGET_TALK):
        for spec in draw(6):
            mine, value = own(spec)
            put(w.replace("{f}", spec.forget), _context(rng, spec, related=mine if rng.random() < 0.7 else None),
                "none", f"forget-talk-{i}", spec, value, ["forget_talk"])
    for i, w in enumerate(NONE_QUESTION):
        for spec in draw(6):
            mine, value = own(spec)
            q = w.replace("{Q}", spec.question).replace("{q}", lower_first(spec.question))
            put(q, _context(rng, spec, related=mine if rng.random() < 0.7 else None), "none", f"question-{i}", spec,
                value, ["question"])
    for i, sentence in enumerate(NONE_GENERIC):
        for spec in draw(2):
            mine, _ = own(spec)
            put(sentence, _context(rng, spec, related=mine if rng.random() < 0.5 else None), "none", f"generic-{i}",
                spec, None, ["generic"])
    return [{"example_id": e.example_id, "text": fix_article(e.text), "existing": list(e.existing), "label": e.label,
             "template_id": e.template_id, "split": e.split, "fact_key": e.fact_key, "value": e.value,
             "tags": list(e.tags)} for e in b.examples]


def render(examples) -> str:
    return "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in examples)


def main():
    out = HERE / "dataset_v3.jsonl"
    if out.exists():
        raise SystemExit("dataset_v3.jsonl already exists; it is frozen")
    data = render(build())
    out.write_text(data, encoding="utf-8")
    counts = {}
    for e in build():
        counts[e["label"]] = counts.get(e["label"], 0) + 1
    print(len(data.splitlines()), counts, hashlib.sha256(data.encode()).hexdigest())


if __name__ == "__main__":
    main()

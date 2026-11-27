"""Labelled memory-action dataset v2: harder than v1. Synthetic only, seeded.

What is harder (policy: docs/context/project/ACTION_DATASET.md, section v2):
- the test split uses fact TYPES the model never saw in training, and unseen wordings;
- each fact type has three paraphrases, so the sentence is not a fixed pattern;
- stored memories are noisy: the related one is not always first, and there are decoys
  (the same kind of fact about another person);
- updates without cue words, and elliptical updates ("Make my review Friday instead.");
- replace-style deletes ("Forget the old one: ...") are updates, not deletes;
- talk about forgetting that is not a request ("I would never want you to forget ...") is none.
"""

from __future__ import annotations

from dataclasses import dataclass

from eq_eval.actions import (  # noqa: F401
    Example,
    _Builder,
    fix_article,
    lower_first,
    split_for,
    write,
)

PER_WRAPPER = 14


@dataclass(frozen=True)
class Spec:
    key: str
    own: tuple[str, ...]  # paraphrases of the user's own fact; {v} is the value
    other: str  # same kind of fact about someone else
    values: tuple[str, ...]
    forget: str  # noun phrase for a delete request
    change: str  # elliptical update; {v} is the new value
    question: str


TIMES = ("6 am", "7 am", "8 am", "11 am", "1 pm", "3 pm", "5 pm", "7 pm", "9 pm")

SPECS = [
    Spec("sister_city", ("My sister Meera lives in {v}.", "Meera, my sister, is based in {v}.",
                         "My sister has settled in {v}."), "My friend Arjun lives in {v}.",
         ("Lisbon", "Oslo", "Cairo", "Lima", "Perth", "Dublin", "Kyoto"), "where my sister lives",
         "make my sister's city {v} instead.", "Which city does my sister live in?"),
    Spec("review_day", ("My project review is on {v}.", "The review of my project takes place on {v}.",
                        "I present my project on {v}."), "My friend's project review is on {v}.",
         ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday"), "when my project review is",
         "make my project review {v} instead.", "On which day is my project review?"),
    Spec("gym_time", ("I go to the gym at {v}.", "My workouts start at {v}.", "{v} is when I hit the gym."),
         "My roommate goes to the gym at {v}.", TIMES, "when I go to the gym",
         "move my gym session to {v}.", "At what time do I go to the gym?"),
    Spec("car_colour", ("I drive a {v} car.", "My car is {v}.", "The car I own is {v}."),
         "My father drives a {v} car.", ("red", "green", "silver", "orange", "purple", "yellow"),
         "what colour my car is", "make my car {v}.", "What colour is my car?"),
    Spec("language", ("I am learning {v}.", "These days I study {v}.", "I have started taking {v} lessons."),
         "My sister is learning {v}.", ("German", "Spanish", "Japanese", "Korean", "Italian", "Arabic"),
         "which language I am learning", "switch the language I study to {v}.", "Which language am I learning?"),
    Spec("job", ("I work as a {v}.", "My job is {v}.", "I earn my living as a {v}."),
         "My cousin works as a {v}.", ("nurse", "teacher", "plumber", "designer", "chemist", "pilot"),
         "what I do for work", "put my job down as {v} instead.", "What do I do for work?"),
    Spec("doctor", ("My doctor is Dr. {v}.", "I see Dr. {v} for check-ups.", "Dr. {v} is my GP."),
         "My mother's doctor is Dr. {v}.", ("Patel", "Novak", "Silva", "Okafor", "Brandt", "Haddad"),
         "who my doctor is", "change my doctor to Dr. {v}.", "Who is my doctor?"),
    Spec("food", ("My favourite food is {v}.", "I love eating {v} more than anything.",
                  "Nothing beats {v} for me."), "My brother's favourite food is {v}.",
         ("ramen", "lasagne", "falafel", "tacos", "paella", "curry"), "what my favourite food is",
         "make {v} my favourite food instead.", "What is my favourite food?"),
    Spec("landlord", ("My landlord is {v}.", "I rent my flat from {v}.", "{v} is the owner of my flat."),
         "My friend's landlord is {v}.", ("Karim", "Greta", "Tomas", "Nadia", "Felix", "Sara"),
         "who my landlord is", "make my landlord {v}.", "Who is my landlord?"),
    Spec("bike", ("I ride a {v} bike.", "My bike is {v}.", "The bicycle I commute on is {v}."),
         "My neighbour rides a {v} bike.", ("blue", "black", "white", "pink", "grey", "teal"),
         "what colour my bike is", "make my bike {v}.", "What colour is my bike?"),
    Spec("manager", ("My manager is {v}.", "I report to {v}.", "{v} is my line manager."),
         "My neighbour's manager is {v}.", ("Priya", "Hannah", "Omar", "Chloe", "Diego", "Ingrid"),
         "who my manager is", "make my manager {v}.", "Who is my manager?"),
    Spec("dog_name", ("My dog is called {v}.", "I named my dog {v}.", "Our family dog answers to {v}."),
         "My neighbour's dog is called {v}.", ("Bruno", "Luna", "Coco", "Rocky", "Mochi", "Biscuit"),
         "my dog's name", "rename my dog {v}.", "What is my dog called?"),
    Spec("bedtime", ("I go to bed at {v}.", "Lights out for me is at {v}.", "My bedtime is {v}."),
         "My roommate goes to bed at {v}.", ("9 pm", "10 pm", "11 pm", "midnight", "1 am"),
         "when I go to bed", "set my bedtime to {v}.", "When do I go to bed?"),
    Spec("coffee", ("I take my coffee {v}.", "My coffee order is {v}.", "I always drink my coffee {v}."),
         "My boss takes her coffee {v}.", ("black", "with oat milk", "with sugar", "iced", "with honey"),
         "how I take my coffee", "make my coffee {v}.", "How do I take my coffee?"),
    Spec("allergy", ("I am allergic to {v}.", "{v} makes me ill, I am allergic.", "My allergy is {v}."),
         "My brother is allergic to {v}.", ("peanuts", "shellfish", "sesame", "mustard", "kiwi", "celery"),
         "what I am allergic to", "change my allergy to {v}.", "What am I allergic to?"),
    Spec("flight_time", ("My flight to Berlin leaves at {v}.", "I fly to Berlin at {v}.",
                         "The Berlin flight I booked departs at {v}."), "My colleague's flight to Madrid leaves at {v}.",
         TIMES, "when my Berlin flight leaves", "move my Berlin flight to {v}.", "When does my flight to Berlin leave?"),
    Spec("hometown", ("I grew up in {v}.", "{v} is where I am from.", "My hometown is {v}."),
         "My partner grew up in {v}.", ("Pune", "Leeds", "Porto", "Hanoi", "Austin", "Tunis"),
         "where I grew up", "make my hometown {v}.", "Where did I grow up?"),
    Spec("instrument", ("I play the {v}.", "I practise the {v} every evening.", "My instrument is the {v}."),
         "My daughter plays the {v}.", ("guitar", "piano", "violin", "flute", "drums", "cello"),
         "which instrument I play", "change my instrument to the {v}.", "Which instrument do I play?"),
]
TEST_TYPES = {"allergy", "flight_time", "hometown", "instrument"}
VAL_TYPES = {"manager", "dog_name", "bedtime", "coffee"}


def split_of_type(spec: Spec) -> str:
    return "test" if spec.key in TEST_TYPES else "val" if spec.key in VAL_TYPES else "train"


NEUTRAL = ["{S}", "{S} Just so you know.", "So, {s}", "Right, {s}", "Okay, {s}", "By the way, {s}", "Oh, and {s}",
           "Quick thing: {s}", "FYI, {s}", "Anyway, {s}", "Not sure if I mentioned it, but {s}",
           "Funny story, {s}", "I was thinking about it today. {S}", "Between us, {s}", "Hey, {s}",
           "Last thing for now: {s}"]
ADD_CUED = ["Remember that {s}", "Please remember: {S}", "Note this down: {S}", "For future reference, {s}",
            "Keep in mind that {s}", "Add this to what you know about me: {S}", "Also, {s}",
            "Another thing about me: {s}", "For your records, {s}"]
UPDATE_CUED = ["Actually, {s}", "Correction: {S}", "That has changed. {S}", "Update: {S}", "Not anymore. {S}",
               "Things changed, {s}", "Scratch that, {s}", "It turns out {s}", "These days {s}", "As of now, {s}",
               "I was mistaken earlier. {S}", "Small change: {S}", "Heads up, {s}"]
REPLACE_DELETE = ["Forget the old one: {S}", "Drop what you had; {s}", "Throw away the old version. {S}",
                  "Ignore what I said before, {s}", "Erase the previous entry and note that {s}"]
ELLIPTICAL = ["Please {c}", "Can you {c}", "Actually, {c}", "Oh, {c}", "Just {c}", "Sorry, {c}", "I would like you to {c}",
              "Hey, {c}", "Quick one: {c}", "Could you {c}"]
DELETE = ["Please forget {f}.", "Forget {f}, I do not want you to keep it.", "Delete what you know about {f}.",
          "Drop {f} from your memory.", "I would rather you did not remember {f}.", "Erase {f}.",
          "Stop remembering {f}.", "Can you forget {f}?", "Never mind about {f}, remove it.",
          "Remove {f} from my profile.", "Please do not keep {f}.", "I want you to forget {f}.",
          "Clear everything you have on {f}; it is not relevant any more.",
          "That is private, so please wipe {f}.", "Honestly, you can delete {f} now.",
          "I changed my mind about sharing {f}, so remove it.", "Let us pretend I never told you {f}."]
DELETE_BARE = ["Forget that.", "Forget I said that.", "Please delete the last thing I told you.",
               "Do not keep what I just said.", "Remove that from your memory.", "Scrap that last note."]
NONE_FORGET_TALK = ["I would never want you to forget {f}.", "Please do not forget {f}, just remind me when I ask.",
                    "Remind me what you have stored about {f}.", "Why would anyone ask you to forget {f}?",
                    "I almost asked you to forget {f}, but never mind.", "Did you keep what I said about {f}?"]
NONE_QUESTION = ["{Q}", "Quick question: {q}", "Hey, {q}", "Can you tell me, {q}", "I was wondering, {q}",
                 "Do you remember? {Q}", "Remind me, {q}"]
NONE_GENERIC = ["Thanks, that helps.", "Good morning!", "Hello again.", "Thank you.", "That makes sense.",
                "Great, thanks.", "How are you today?", "Tell me a fun fact.", "What is a healthy snack?",
                "Any tips for a good night's sleep?", "What do you remember about me?", "How does your memory work?",
                "Do you keep notes about me?", "Can you summarise what I told you?", "I bought oat milk at the shop.",
                "The bus was late this morning.", "I finished a book about gardens.", "It rained all weekend.",
                "I tried a new coffee shop near the park.", "My phone battery is getting old.",
                "Do you ever forget things?", "Why do assistants forget things sometimes?"]


def _fill(wrapper: str, text: str, key: str, low: str) -> str:
    return wrapper.replace("{" + key + "}", text).replace("{" + low + "}", lower_first(text))


def _context(rng, spec, pool, related=None, decoy=False):
    """Stored memories closest to the message: noisy, the related one is not always first."""
    items = []
    for other in rng.sample([s for s in pool if s.key != spec.key], rng.randint(0, 2)):
        items.append(other.own[0].format(v=rng.choice(other.values)))
    if decoy:
        items.insert(0, spec.other.format(v=rng.choice(spec.values)))
    if related:
        items.insert(0 if rng.random() < 0.7 else min(1, len(items)), related)
    return tuple(items)


def _own(rng, spec, value=None):
    value = value or rng.choice(spec.values)
    return spec.own[rng.randrange(len(spec.own))].format(v=value), value


def build(seed: int = 1) -> list[Example]:
    b = _Builder(seed)
    rng = b.rng
    pools = {s: [x for x in SPECS if split_of_type(x) == s] for s in ("train", "val", "test")}

    def draw(split, n):
        types = pools[split]
        for i in range(n):
            yield types[i % len(types)]

    def other_value(spec, value):
        return rng.choice([v for v in spec.values if v != value])

    for i, wrapper in enumerate(NEUTRAL):
        split, tid = split_for(i), f"neutral-{i}"
        for spec in draw(split, PER_WRAPPER):
            text, value = _own(rng, spec)
            pool = pools[split]
            b.add(_fill(wrapper, text, "S", "s"), _context(rng, spec, pool, decoy=rng.random() < 0.4), "add",
                  tid, split, spec, value, ["uncued"])
            old, _ = _own(rng, spec, other_value(spec, value))
            b.add(_fill(wrapper, text, "S", "s"), _context(rng, spec, pool, related=old), "update", tid, split,
                  spec, value, ["uncued", "needs_context"])
            theirs = spec.other.format(v=value)
            mine, _ = _own(rng, spec, other_value(spec, value))
            b.add(_fill(wrapper, theirs, "S", "s"),
                  _context(rng, spec, pool, related=mine if rng.random() < 0.5 else None), "none", tid, split,
                  spec, value, ["other_person"])
    for i, wrapper in enumerate(ADD_CUED):
        split = split_for(i)
        for spec in draw(split, PER_WRAPPER):
            text, value = _own(rng, spec)
            b.add(_fill(wrapper, text, "S", "s"), _context(rng, spec, pools[split], decoy=rng.random() < 0.4),
                  "add", f"add-{i}", split, spec, value, ["cued"])
    for i, wrapper in enumerate(UPDATE_CUED):
        split = split_for(i)
        for spec in draw(split, PER_WRAPPER):
            text, value = _own(rng, spec)
            old, _ = _own(rng, spec, other_value(spec, value))
            b.add(_fill(wrapper, text, "S", "s"), _context(rng, spec, pools[split], related=old), "update",
                  f"update-{i}", split, spec, value, ["cued"])
    for i, wrapper in enumerate(REPLACE_DELETE):
        split = split_for(i)
        for spec in draw(split, PER_WRAPPER):
            text, value = _own(rng, spec)
            old, _ = _own(rng, spec, other_value(spec, value))
            b.add(_fill(wrapper, text, "S", "s"), _context(rng, spec, pools[split], related=old), "update",
                  f"replace-{i}", split, spec, value, ["replace_style"])
    for i, wrapper in enumerate(ELLIPTICAL):
        split = split_for(i)
        for spec in draw(split, PER_WRAPPER):
            value = rng.choice(spec.values)
            text = wrapper.replace("{c}", spec.change.format(v=value))
            text = text[0].upper() + text[1:]
            if wrapper.startswith(("Can you", "Could you")):
                text = text[:-1] + "?"
            old, _ = _own(rng, spec, other_value(spec, value))
            pool = pools[split]
            b.add(text, _context(rng, spec, pool, related=old), "update", f"elliptic-{i}", split, spec, value,
                  ["elliptical", "needs_context"])
            b.add(text, _context(rng, spec, pool, decoy=rng.random() < 0.5), "none", f"elliptic-{i}", split, spec,
                  value, ["elliptical", "no_target"])
    for i, wrapper in enumerate(DELETE):
        split = split_for(i)
        for spec in draw(split, PER_WRAPPER):
            mine, value = _own(rng, spec)
            b.add(wrapper.replace("{f}", spec.forget), _context(rng, spec, pools[split], related=mine,
                                                                 decoy=rng.random() < 0.3),
                  "delete", f"delete-{i}", split, spec, value, ["named"])
    for i, sentence in enumerate(DELETE_BARE):
        split = split_for(i)
        for spec in draw(split, PER_WRAPPER):
            mine, value = _own(rng, spec)
            b.add(sentence, _context(rng, spec, pools[split], related=mine), "delete", f"delete-bare-{i}", split,
                  spec, value, ["needs_context"])
    for i, wrapper in enumerate(NONE_FORGET_TALK):
        split = split_for(i)
        for spec in draw(split, PER_WRAPPER):
            mine, value = _own(rng, spec)
            b.add(wrapper.replace("{f}", spec.forget),
                  _context(rng, spec, pools[split], related=mine if rng.random() < 0.7 else None), "none",
                  f"forget-talk-{i}", split, spec, value, ["forget_talk"])
    for i, wrapper in enumerate(NONE_QUESTION):
        split = split_for(i)
        for spec in draw(split, PER_WRAPPER):
            mine, value = _own(rng, spec)
            q = wrapper.replace("{Q}", spec.question).replace("{q}", lower_first(spec.question))
            b.add(q, _context(rng, spec, pools[split], related=mine if rng.random() < 0.7 else None), "none",
                  f"question-{i}", split, spec, value, ["question"])
    for i, sentence in enumerate(NONE_GENERIC):
        split = split_for(i)
        for spec in draw(split, 6):
            mine, _ = _own(rng, spec)
            b.add(sentence, _context(rng, spec, pools[split], related=mine if rng.random() < 0.5 else None),
                  "none", f"generic-{i}", split, None, None, ["generic"])
    return [Example(e.example_id, fix_article(e.text), e.existing, e.label, e.template_id, e.split, e.fact_key,
                    e.value, e.tags) for e in b.examples]


def memory_kind(memory: str) -> tuple[str | None, bool]:
    """(fact type, is_other_person_form) of a stored sentence made by this generator."""
    import re

    memory = re.sub(r"\ban ([aeiouAEIOU])", r"a \1", memory)  # undo fix_article for matching
    for spec in SPECS:
        for form in (*spec.own, spec.other):
            if re.fullmatch(re.escape(form).replace(r"\{v\}", ".+"), memory):
                return spec.key, form == spec.other
    return None, False


def build_v2_1(seed: int = 1) -> list[Example]:
    """v2.1: v2 with D-071 applied. An elliptical change with no related stored memory is an add
    (consistent with D-068), not none. Everything else, including every text, is identical to v2."""
    out = []
    for e in build(seed):
        if "no_target" in e.tags:
            e = Example(e.example_id, e.text, e.existing, "add", e.template_id, e.split, e.fact_key, e.value,
                        (*e.tags, "relabelled_d071"))
        out.append(e)
    return out

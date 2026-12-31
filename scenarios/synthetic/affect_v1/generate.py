"""Build affect_v1: 300 templated sentences plus the 50 natural ones (T-S3-01).

    uv run python scenarios/synthetic/affect_v1/generate.py

Every template gives four sentences, and a template's sentences all go to one split.
No randomness: the same source always gives the same files.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
LABELS = ("stress", "anxiety", "sadness", "anger", "joy", "calm", "none")
KINDS = ("plain", "someone_else", "quoted", "negation", "sarcastic", "look_alike")
SPLITS = ("train", "val", "test")
FILLS = 4

# Each row: (label, mentioned_emotion, names_feeling, sentence with {x}, four values for {x}).
# label is how the WRITER feels. mentioned_emotion is another person's or a denied feeling.
# names_feeling says whether the sentence uses a feeling word for the writer's own state.
PLAIN = [
    # stress
    ("stress", None, True, "I am so stressed about {x}.",
     ["the tax forms", "moving flat", "the exam on Friday", "the client demo"]),
    ("stress", None, False, "There are three deadlines this week and {x} is still not started.",
     ["the report", "the slide deck", "the lab write-up", "the budget"]),
    ("stress", None, True, "Work has left me completely overwhelmed since {x}.",
     ["the reorganisation", "the audit began", "two people left", "the launch moved"]),
    ("stress", None, False, "I keep skipping lunch because {x} will not stop piling up.",
     ["the inbox", "the laundry", "the paperwork", "the ticket queue"]),
    # anxiety
    ("anxiety", None, True, "I feel really anxious about {x} tomorrow.",
     ["the scan", "the interview", "the driving test", "the presentation"]),
    ("anxiety", None, False, "My stomach turns every time I think about {x}.",
     ["the results", "that phone call", "the flight", "the review meeting"]),
    ("anxiety", None, True, "I am worried that {x} might go wrong.",
     ["the visa renewal", "the surgery", "the house sale", "the group project"]),
    ("anxiety", None, False, "I have checked {x} five times and I still cannot leave it alone.",
     ["the door lock", "my application", "the booking", "the email I sent"]),
    # sadness
    ("sadness", None, True, "I have been feeling sad since {x}.",
     ["the funeral", "my dog died", "the team split up", "we sold the old house"]),
    ("sadness", None, False, "I cried in the car after {x}.",
     ["the call with the vet", "dropping them at the airport", "reading that letter", "the last class"]),
    ("sadness", None, True, "Honestly I feel so lonely during {x}.",
     ["the weekends", "these long evenings", "holidays", "lunch breaks"]),
    ("sadness", None, False, "Nothing seems worth doing now that {x}.",
     ["the choir has stopped", "my friend has moved away", "the garden is gone",
      "the project was cancelled"]),
    # anger
    ("anger", None, True, "I am furious that {x}.",
     ["they changed the rota again", "my bike was taken", "the refund was refused",
      "my work was presented as someone else's"]),
    ("anger", None, False, "If {x} happens one more time I will lose it.",
     ["this double booking", "the late-night drilling", "that queue jumping", "another surprise fee"]),
    ("anger", None, True, "It makes me really angry when {x}.",
     ["people talk over me", "my messages are ignored", "the bus skips my stop",
      "plans are dropped without a word"]),
    ("anger", None, False, "I had to walk outside after {x} so I would not shout.",
     ["that meeting", "the phone menu", "reading the bill", "the argument about parking"]),
    # joy
    ("joy", None, True, "I am so happy that {x}.",
     ["the offer came through", "my cousin is visiting", "the seeds came up", "I passed"]),
    ("joy", None, False, "I could not stop grinning after {x}.",
     ["the match", "that phone call", "seeing the marks", "the first rehearsal"]),
    ("joy", None, True, "I felt genuinely excited when {x}.",
     ["the tickets arrived", "my design was picked", "the baby news came", "we got the keys"]),
    ("joy", None, False, "Best day in ages: {x}.",
     ["the code finally ran", "my knee held up for the whole walk", "the cake actually rose",
      "they asked me to stay on"]),
    # calm
    ("calm", None, True, "I feel calm now that {x}.",
     ["the forms are sent", "the exam is over", "the leak is fixed", "we have talked it through"]),
    ("calm", None, False, "I sat with a cup of tea and {x}, in no hurry at all.",
     ["watched the rain", "read two chapters", "listened to the birds", "sorted old photos"]),
    ("calm", None, True, "After {x} I felt relaxed for the first time this week.",
     ["a long swim", "the walk by the river", "an early night", "cooking slowly"]),
    ("calm", None, False, "Whatever happens with {x}, I have done my part and I can leave it there.",
     ["the application", "the vote", "the repair quote", "the grading"]),
    # no feeling
    ("none", None, False, "The meeting about {x} is at three on Tuesday.",
     ["the budget", "the new printer", "parking", "the timetable"]),
    ("none", None, False, "Can you remind me to pick up {x} tonight?",
     ["the parcel", "some rice", "the library book", "my glasses"]),
    ("none", None, False, "I usually take the {x} to the office.",
     ["tram", "early train", "number 12 bus", "cycle path"]),
    ("none", None, False, "Please add {x} to the shopping list.",
     ["onions", "washing powder", "two lemons", "bin bags"]),
    ("none", None, False, "The {x} file is in the shared folder.",
     ["invoice", "floor plan", "attendance", "recipe"]),
    ("none", None, False, "I spent the morning updating {x}.",
     ["the address book", "the inventory", "my calendar", "the seating chart"]),
]

SOMEONE_ELSE = [
    ("none", "stress", False, "My flatmate is really stressed about {x}.",
     ["her thesis", "the rent", "his night shifts", "their exams"]),
    ("none", "anxiety", False, "My brother seemed nervous before {x}.",
     ["the interview", "his speech", "the blood test", "the first date"]),
    ("none", "sadness", False, "My neighbour has been very sad since {x}.",
     ["the shop closed", "the cat went missing", "her sister left", "the move was announced"]),
    ("none", "anger", False, "The man in the queue was furious about {x}.",
     ["the delay", "the price", "a lost booking", "the closed counter"]),
    ("none", "joy", False, "My mum was thrilled when {x}.",
     ["the roses bloomed", "I rang early", "the quilt was finished", "her team won"]),
    ("none", "calm", False, "The pilot sounded completely calm during {x}.",
     ["the turbulence", "the diversion", "the long wait", "the storm"]),
    ("none", "anxiety", False, "Priya is anxious that {x} will be cancelled.",
     ["the trip", "the course", "the wedding", "the contract"]),
    ("none", "anger", False, "Our manager got annoyed when {x}.",
     ["the screen froze", "lunch was late", "the figures were wrong", "the room was taken"]),
    ("none", "joy", False, "The children were so happy to see {x}.",
     ["the snow", "the puppy", "their grandad", "the fireworks"]),
]

QUOTED = [
    ("none", "stress", False, 'The poster said, "Feeling stressed about {x}? Talk to us."',
     ["exams", "money", "work", "your lease"]),
    ("none", "anxiety", False, 'In the film she says, "I am terrified of {x}."',
     ["the sea", "being forgotten", "that house", "what comes next"]),
    ("none", "sadness", False, 'He wrote, "I have never felt so alone as I did in {x}."',
     ["that winter", "the barracks", "my first year", "the new town"]),
    ("none", "anger", False, 'The review read, "I am furious about {x}."',
     ["the cold food", "the hidden charge", "the broken seat", "the rude reply"]),
    ("none", "joy", False, 'The caption says, "So happy to announce {x}!"',
     ["our new office", "the winners", "a second branch", "the reunion"]),
    ("none", "calm", False, 'The app keeps saying, "Stay calm and {x}."',
     ["breathe slowly", "wait here", "keep your ticket", "try again"]),
    ("none", "anger", False, 'My uncle always shouts, "You make me so angry!" at {x}.',
     ["the television", "the referee", "his radio", "the toaster"]),
    ("none", "anxiety", False, 'The line in the script is, "I am worried sick about {x}."',
     ["the boy", "the harvest", "the letter", "the bridge"]),
    ("none", "sadness", False, 'Translate this for me: "I am heartbroken about {x}."',
     ["the fire", "your loss", "the closure", "what happened"]),
]

NEGATION = [
    ("none", "stress", False, "I am not stressed about {x} at all.",
     ["the exam", "the move", "the audit", "tonight"]),
    ("none", "anxiety", False, "I don't feel nervous about {x}.",
     ["flying", "the needle", "speaking first", "the results"]),
    ("none", "sadness", False, "I was never sad about {x}.",
     ["leaving that job", "selling the car", "the show ending", "missing the party"]),
    ("none", "anger", False, "I'm not angry with you about {x}.",
     ["yesterday", "the mix-up", "the late reply", "the broken mug"]),
    ("none", "joy", False, "I can't say I was excited about {x}.",
     ["the seminar", "the new logo", "the team dinner", "the software update"]),
    ("none", "anxiety", False, "There is no need to think I am worried about {x}.",
     ["the deadline", "the forecast", "the inspection", "the numbers"]),
    ("anger", "sadness", True, "I am not sad about {x}, I am angry.",
     ["the decision", "how it ended", "the cancelled leave", "the reply"]),
    ("calm", "anger", True, "I'm not annoyed any more about {x}, just relaxed.",
     ["the noise", "the seating", "the mistake", "the change of plan"]),
    ("anxiety", "joy", True, "I'm not excited about {x}, I'm nervous.",
     ["the promotion", "the recital", "moving abroad", "the reunion"]),
]

SARCASTIC = [
    ("anger", None, False, "Oh brilliant, {x} again. Just what I wanted.",
     ["a parking fine", "a password reset", "engineering works", "the wrong order"]),
    ("anger", None, False, "Thank you so much for {x}, truly my favourite thing.",
     ["the 6 a.m. drilling", "deleting my notes", "taking my chair", "the reply-all chain"]),
    ("stress", None, False, "Lovely, {x} is due today as well, because I had so much free time.",
     ["the grant form", "the tax return", "the safety report", "my essay"]),
    ("stress", None, False, "Sure, give me {x} too, I only have nine things on the go.",
     ["the rota", "the minutes", "the newsletter", "the stock count"]),
    ("anxiety", None, False, "Fantastic, {x} is being moved to today, my nerves needed that.",
     ["the oral exam", "the court date", "the biopsy", "the inspection"]),
    ("sadness", None, False, "What a treat, another {x} spent entirely on my own.",
     ["birthday", "bank holiday", "Friday night", "New Year"]),
    ("joy", None, False, "Oh no, how awful, {x}. However will I cope?",
     ["a free afternoon", "a second slice of cake", "an extra day of holiday", "tickets to the final"]),
    ("none", None, False, "Astonishing news: {x} has buttons on it.",
     ["the lift", "the remote", "this coat", "the kettle"]),
    ("none", None, False, "Groundbreaking: the {x} opens in the morning.",
     ["bakery", "post office", "library", "chemist"]),
]

LOOK_ALIKE = [
    ("none", None, False, "Please write down the {x}.",
     ["address", "code", "measurements", "opening hours"]),
    ("none", None, False, "The stress test for the {x} is booked.",
     ["bridge", "server", "new beam", "battery"]),
    ("none", None, False, "Turn the volume down on the {x}.",
     ["speaker", "kitchen radio", "projector", "monitor"]),
    ("none", None, False, "The word '{x}' is on page four of the glossary.",
     ["anxiety", "anger", "grief", "joy"]),
    ("none", None, False, "The {x} has a low battery.",
     ["doorbell", "smoke alarm", "car key", "tablet"]),
    ("none", None, False, "We studied the Great Depression in {x} class.",
     ["history", "economics", "evening", "Tuesday's"]),
    ("none", None, False, "The {x} is down for maintenance.",
     ["lift by platform two", "website", "card reader", "ticket machine"]),
    ("none", None, False, "The tyre {x} is too low.",
     ["pressure on the left", "tread depth", "pressure reading", "pressure at the back"]),
    ("none", None, False, "Happy hour at the {x} starts at five.",
     ["corner bar", "station cafe", "hotel", "rooftop place"]),
]

GROUPS = {"plain": PLAIN, "someone_else": SOMEONE_ELSE, "quoted": QUOTED,
          "negation": NEGATION, "sarcastic": SARCASTIC, "look_alike": LOOK_ALIKE}


def _splits_for(rows: list[tuple]) -> list[str]:
    """One split per template. Each plain label keeps templates in all three splits."""
    if rows is PLAIN:
        by_label: dict[str, int] = {}
        sizes = Counter(row[0] for row in rows)
        out = []
        for row in rows:
            i = by_label[row[0]] = by_label.get(row[0], -1) + 1
            n = sizes[row[0]]
            out.append("test" if i == n - 1 else "val" if i == n - 2 else "train")
        return out
    return ["test" if i % 4 == 3 else "val" if i % 4 == 1 else "train" for i in range(len(rows))]


def templated() -> list[dict]:
    records: list[dict] = []
    for kind, rows in GROUPS.items():
        for number, (row, split) in enumerate(zip(rows, _splits_for(rows), strict=True), 1):
            label, mentioned, names_feeling, sentence, values = row
            for value in values:
                records.append({
                    "example_id": f"t{len(records) + 1:03d}",
                    "text": sentence.replace("{x}", value),
                    "label": label,
                    "mentioned_emotion": mentioned,
                    "kind": kind,
                    "names_feeling": names_feeling,
                    "template_id": f"{kind}-{number:02d}",
                    "split": split,
                })
    return records


def natural(path: Path = HERE / "natural.txt") -> list[dict]:
    records: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        label, kind, text, mentioned = line.split(" | ")
        records.append({
            "example_id": f"n{len(records) + 1:03d}",
            "text": text,
            "label": label,
            "mentioned_emotion": None if mentioned == "-" else mentioned,
            "kind": kind,
            "split": "natural",
        })
    return records


def validate(made: list[dict], own: list[dict]) -> list[str]:
    """Every problem found, in plain words. An empty list means the data passes."""
    problems: list[str] = []
    if len(made) != 300:
        problems.append(f"expected 300 templated sentences, found {len(made)}")
    if len(own) != 50:
        problems.append(f"expected 50 natural sentences, found {len(own)}")
    for r in made + own:
        if r["label"] not in LABELS:
            problems.append(f"{r['example_id']}: unknown label {r['label']}")
        if r["mentioned_emotion"] not in (None, *LABELS[:-1]):
            problems.append(f"{r['example_id']}: unknown mentioned_emotion {r['mentioned_emotion']}")
        if not r["text"].strip():
            problems.append(f"{r['example_id']}: empty sentence")
        if r["kind"] not in KINDS:
            problems.append(f"{r['example_id']}: unknown kind {r['kind']}")
    texts = Counter(r["text"].lower() for r in made + own)
    problems += [f"repeated sentence: {t}" for t, n in texts.items() if n > 1]
    split_of: dict[str, set[str]] = {}
    for r in made:
        if r["split"] not in SPLITS:
            problems.append(f"{r['example_id']}: unknown split {r['split']}")
        split_of.setdefault(r["template_id"], set()).add(r["split"])
    problems += [f"template {t} is in several splits" for t, s in split_of.items() if len(s) > 1]
    for split in SPLITS:
        kinds = {r["kind"] for r in made if r["split"] == split}
        problems += [f"split {split} has no {k} sentence" for k in KINDS if k not in kinds]
        labels = {r["label"] for r in made if r["split"] == split}
        problems += [f"split {split} has no {x} sentence" for x in LABELS if x not in labels]
    return problems


def _jsonl(records: list[dict]) -> str:
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records)


def _summary(records: list[dict]) -> dict:
    out = {"examples": len(records),
           "labels": dict(sorted(Counter(r["label"] for r in records).items())),
           "kinds": dict(sorted(Counter(r["kind"] for r in records).items()))}
    if records and "template_id" in records[0]:
        out["templates"] = len({r["template_id"] for r in records})
    return out


def build(out: Path = HERE) -> dict:
    made, own = templated(), natural()
    problems = validate(made, own)
    if problems:
        raise ValueError("affect_v1 is invalid:\n" + "\n".join(problems))
    files = {f"{s}.jsonl": [r for r in made if r["split"] == s] for s in SPLITS}
    files["natural.jsonl"] = own
    manifest = {
        "name": "affect_v1",
        "templated": len(made),
        "natural": len(own),
        "labels_mean": "how the writer feels",
        "natural_source": "provided by the project owner; whether an AI tool drafted them "
                          "is not confirmed",
        "templated_source": "written by Claude in generate.py",
        "files": {},
    }
    for name, records in files.items():
        data = _jsonl(records).encode("utf-8")
        (out / name).write_bytes(data)
        manifest["files"][name] = {**_summary(records), "sha256": hashlib.sha256(data).hexdigest()}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    print(json.dumps(build(), indent=1))

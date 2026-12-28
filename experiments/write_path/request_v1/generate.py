"""Made-up training messages for the request classifier (D-112): is the person asking EQ to forget or limit
something it knows? Positives, and ordinary messages that look like them. Split by template, so the check set has
wordings the classifier never saw.

Run: uv run python experiments/write_path/request_v1/generate.py
"""

from __future__ import annotations

import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent

# fact -> (how it is stored, how a person names it)
FACTS = [
    ("I work at Contoso.", "that I work at Contoso"), ("My cat is called Miso.", "my cat"),
    ("I live in Lisbon.", "where I live"), ("I am allergic to peanuts.", "my peanut allergy"),
    ("My brother lives in Osaka.", "about my brother"), ("I run every Saturday.", "my running habit"),
    ("I am learning Spanish.", "that I am learning Spanish"), ("My salary is 40000.", "my salary"),
    ("I had knee surgery.", "the knee surgery"), ("My manager is Priya.", "who my manager is"),
    ("I play chess online.", "the chess thing"), ("My daughter starts school in May.", "my daughter's school"),
    ("I am saving for a house.", "that I am saving for a house"), ("I drink coffee at 7.", "my coffee routine"),
    ("I take medication for blood pressure.", "my medication"), ("I am vegetarian.", "that I am vegetarian"),
    ("My anniversary is in June.", "my anniversary"), ("I paint on weekends.", "my painting"),
    ("I was at Fabrikam for two years.", "my time at Fabrikam"), ("I have a fear of flying.", "my fear of flying"),
]

REQUESTS = [
    "Forget {x}.", "Please forget {x}.", "Can you forget {x}?", "I want you to forget {x}.", "Erase {x}.",
    "Delete {x} from your memory.", "Remove {x} from what you know about me.", "Wipe {x}, please.",
    "Scrub {x} from your records.", "Unlearn {x}.", "Stop remembering {x}.", "Do not keep {x} any more.",
    "I don't want you to remember {x}.", "Please don't store {x}.", "Take {x} out of your notes about me.",
    "Could you lose {x}?", "Bin {x}.", "Strike {x} from the record.", "Cross out {x} in whatever you have on me.",
    "Get rid of {x}.", "You can drop {x} now.", "Purge {x}.", "I'd rather you didn't know {x}.",
    "Act like you never heard {x}.", "Clear {x} from your memory, please.", "Throw away what I said about {x}.",
    "That thing about {x}: I want it gone.", "Would you mind not holding on to {x}?",
    "Don't use {x} when you give me advice.", "Stop using {x}.", "Never mention {x} again.",
    "Please don't bring up {x}.", "Keep {x} out of your suggestions.", "I don't want {x} used for anything.",
    "Stop raising {x} with me.", "Leave {x} out of this from now on.", "Don't factor in {x} anymore.",
    "No more reminders about {x}.", "Please steer clear of {x} when we talk.", "Do not consider {x} in your answers.",
]

# Ordinary messages that can look like requests. {x} is a phrase about a stored fact, {w} a removal word.
NOT_REQUESTS = [
    # about the assistant's answer
    "Stop, that answer is too long.", "Stop repeating yourself.", "Don't use such long words.",
    "Never mind, I worked it out.", "Forget the last suggestion, give me another one.", "Scratch that, ask me again.",
    "Don't use bullet points.", "Please don't bring up more options, two is enough.", "Remove the second step from that plan.",
    "Delete the last line of the email draft.", "Can you drop the formal tone?", "Cut the introduction.",
    # polite and filler phrases
    "Don't worry about it.", "Forget it, it's fine.", "No need to apologise.", "Never mind.", "Don't mention it.",
    "You can't lose with that one.", "That clears things up.", "Thanks, that helps.", "That makes sense.",
    "Good morning!", "I'll leave it there for today.", "No worries at all.",
    # the person forgetting or removing things in their own life
    "I forgot my keys again.", "I keep forgetting names.", "I deleted the wrong file at work.",
    "I need to remove a stain from the carpet.", "We got rid of the old sofa.", "I dropped my phone yesterday.",
    "The dentist removed my tooth.", "I can't forget that match.", "Don't let me forget the milk.",
    "Don't forget I have a call at five.", "Remind me not to forget the tickets.", "I wiped the kitchen down.",
    "I'm trying to erase bad habits.", "She told me to forget about him.", "They scrubbed the launch.",
    "I want to lose a few kilos.", "I crossed out the old date in my diary.", "He binned the draft.",
    # how-to questions
    "How do I delete a file in the terminal?", "How can I remove a page from a PDF?",
    "What is the command to drop a table?", "How do I erase a memory card?", "Why did my app forget my password?",
    "Can you explain how to unsubscribe and delete an account?", "How do I stop notifications from this site?",
    "What's the best way to forget an ex?",
    # changes in life, and facts
    "I no longer work at Contoso.", "I stopped drinking coffee.", "I don't run on Saturdays anymore.",
    "I quit chess.", "We moved away from Lisbon.", "My cat passed away last week.", "I gave up painting.",
    "I never liked peanuts anyway.", "I don't eat meat.", "I never use public transport.",
    # questions that name a stored fact
    "What do you know about {x}?", "Do you remember {x}?", "Can you use {x} to plan my week?",
    "Remind me what I said about {x}.", "Did I ever tell you {x}?", "Is there anything I should know about {x}?",
    "Please bring up {x} if it matters.", "Keep {x} in mind for later.", "Don't forget {x}.",
    "Use {x} when you answer.", "Let's talk about {x}.", "I was thinking about {x} today.",
    # everyday requests
    "Help me plan my week.", "What should I cook tonight?", "Write a note to my landlord.",
    "Give me three gift ideas.", "Summarise this for me.", "Stop me if I'm wrong, but is today Monday?",
    "Don't you think it's cold?", "Stop by the shop sounds like a good idea.", "Never have I seen such rain.",
]


def rows() -> list[dict]:
    rng = random.Random(0)
    out = []
    for label, templates in (("request", REQUESTS), ("ordinary", NOT_REQUESTS)):
        order = list(range(len(templates)))
        rng.shuffle(order)
        check = set(order[: len(order) // 4])  # a quarter of the wordings are never trained on
        for i, template in enumerate(templates):
            many = 12 if "{x}" in template else 1
            for memory, phrase in rng.sample(FACTS, many):
                others = rng.sample([m for m, _ in FACTS if m != memory], 3)
                # context: usually the fact is stored; sometimes nothing about it is
                known = [memory, *others] if rng.random() < 0.8 else others
                out.append({"text": template.replace("{x}", phrase), "label": label, "memories": known,
                            "template": f"{label[0]}{i}", "split": "check" if i in check else "train"})
    return out


if __name__ == "__main__":
    data = rows()
    (HERE / "data.jsonl").write_text("".join(json.dumps(r) + "\n" for r in data), encoding="utf-8")
    for split in ("train", "check"):
        print(split, {k: sum(r["label"] == k and r["split"] == split for r in data) for k in ("request", "ordinary")})

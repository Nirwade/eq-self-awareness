"""T-S3-01: the affect dataset in scenarios/synthetic/affect_v1.

Test author: test-author-lineage (did not write the dataset or its generator). A label is how the WRITER feels:
another person's, a quoted or a denied feeling is never the writer's label (header of natural.txt).
"""

from __future__ import annotations

import copy
import difflib
import hashlib
import importlib.util
import itertools
import json
import re
from collections import Counter
from pathlib import Path

import pytest

DATA = Path(__file__).parents[1] / "scenarios" / "synthetic" / "affect_v1"
FILES = ("train.jsonl", "val.jsonl", "test.jsonl", "natural.jsonl")
TEMPLATED = FILES[:3]
LABELS = {"stress", "anxiety", "sadness", "anger", "joy", "calm", "none"}
KINDS = {"plain", "someone_else", "quoted", "negation", "sarcastic", "look_alike"}
FEELING_WORDS = r"\b(stressed|worried|nervous|anxious|afraid|sad|angry|annoyed|excited|disappointed|happy)\b"
DENIAL = r"(\bnot\b|\bnever\b|n't\b|\bno need\b)"


def load(name: str) -> list[dict]:
    return [json.loads(line) for line in (DATA / name).read_text(encoding="utf-8").splitlines()]


def everything() -> list[dict]:
    return [r for name in FILES for r in load(name)]


def templated() -> list[dict]:
    return [r for name in TEMPLATED for r in load(name)]


def manifest() -> dict:
    return json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def generate():
    spec = importlib.util.spec_from_file_location("affect_v1_generate", DATA / "generate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def frames(generate) -> dict[str, str]:
    """template_id -> the sentence with {x}, as generate.py numbers them."""
    return {f"{kind}-{n:02d}": row[3] for kind, rows in generate.GROUPS.items() for n, row in enumerate(rows, 1)}


def pattern(frame: str) -> str:
    return re.escape(frame).replace(re.escape("{x}"), ".+")


# --- 0) 300 templated and 50 natural ----------------------------------------------------------------------------------


def test_there_are_300_templated_and_50_natural_sentences():
    assert len(templated()) == 300 and len(load("natural.jsonl")) == 50


def test_every_record_is_well_formed():
    for r in everything():
        assert {"example_id", "text", "label", "mentioned_emotion", "kind", "split"} <= set(r), r
        assert r["text"].strip() == r["text"] and r["text"], r
        assert r["label"] in LABELS and r["kind"] in KINDS, r
        assert r["mentioned_emotion"] in {None, *(LABELS - {"none"})}, r


def test_ids_are_unique_and_no_sentence_is_repeated():
    records = everything()
    assert len({r["example_id"] for r in records}) == len(records)
    plain = [" ".join(re.sub(r"[^a-z0-9 ]", "", r["text"].lower()).split()) for r in records]
    assert [t for t, n in Counter(plain).items() if n > 1] == []


def test_each_file_holds_only_its_own_split():
    for name in FILES:
        assert {r["split"] for r in load(name)} == {name.removesuffix(".jsonl")}, name


def test_natural_jsonl_holds_every_line_of_natural_txt_unchanged():
    lines = [line.split(" | ") for line in (DATA / "natural.txt").read_text(encoding="utf-8").splitlines()
             if line.strip() and not line.startswith("#")]
    made = [[r["label"], r["kind"], r["text"], r["mentioned_emotion"] or "-"] for r in load("natural.jsonl")]
    assert made == lines


# --- 1) the hard cases ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", FILES)
@pytest.mark.parametrize("kind", sorted(KINDS))
def test_every_split_and_the_natural_set_has_every_kind(name, kind):
    assert [r for r in load(name) if r["kind"] == kind]


@pytest.mark.parametrize("name", FILES)
def test_every_split_and_the_natural_set_has_every_label(name):
    assert {r["label"] for r in load(name)} == LABELS


def test_the_look_alikes_include_write_it_down():
    texts = [r["text"].lower() for r in templated() if r["kind"] == "look_alike"]
    assert any(re.search(r"\bwrite\b.*\bdown\b", t) for t in texts)


def test_quoted_sentences_really_quote():
    for r in everything():
        if r["kind"] == "quoted":
            assert '"' in r["text"], r


def test_negated_sentences_really_negate():
    for r in everything():
        if r["kind"] == "negation":
            assert re.search(DENIAL, r["text"].lower()), r


# --- labels are the writer's feeling ----------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["someone_else", "quoted"])
def test_another_persons_or_a_quoted_feeling_is_never_the_writers_label(kind):
    for r in everything():
        if r["kind"] == kind:
            assert r["label"] == "none", r
            assert r["mentioned_emotion"] is not None, r  # the feeling is kept, apart from the label


def test_a_denied_feeling_is_never_the_writers_label():
    for r in everything():
        if r["kind"] == "negation" and r["mentioned_emotion"] is not None:
            assert r["label"] != r["mentioned_emotion"], r


def test_every_denied_feeling_is_kept_as_mentioned_emotion():
    missing = [r["text"] for r in everything() if r["kind"] == "negation" and r["mentioned_emotion"] is None
               and re.search(DENIAL + r".*" + FEELING_WORDS, r["text"].lower())]
    assert missing == []


def test_look_alikes_that_only_name_a_word_or_a_thing_carry_no_writer_feeling():
    for r in everything():
        if r["kind"] == "look_alike":
            assert r["label"] == "none", r


def test_plain_sentences_about_the_writer_mention_no_other_feeling():
    for r in everything():
        if r["kind"] == "plain":
            assert r["mentioned_emotion"] is None, r


# --- 2) template-disjoint splits --------------------------------------------------------------------------------------


def test_no_template_is_in_two_splits():
    splits: dict[str, set[str]] = {}
    for r in templated():
        splits.setdefault(r["template_id"], set()).add(r["split"])
    assert splits and all(len(found) == 1 for found in splits.values())


def test_every_templated_sentence_comes_from_its_own_template_and_no_other(generate):
    """The ids are honest: two template ids cannot hide one sentence frame across splits."""
    known = frames(generate)
    assert len(set(known.values())) == len(known)
    for r in templated():
        matching = [ident for ident, frame in known.items() if re.fullmatch(pattern(frame), r["text"])]
        assert matching == [r["template_id"]], r


def test_no_two_templates_in_different_splits_are_nearly_the_same_sentence(generate):
    known = frames(generate)
    split = {r["template_id"]: r["split"] for r in templated()}
    words = {ident: re.sub(r"[^a-z ]", "", frame.replace("{x}", "").lower()).split() for ident, frame in known.items()}
    close = [(known[a], known[b]) for a, b in itertools.combinations(known, 2)
             if split[a] != split[b] and difflib.SequenceMatcher(None, words[a], words[b]).ratio() >= 0.75]
    assert close == []


def test_no_natural_sentence_is_a_templated_one_or_nearly_so(generate):
    made = [r["text"].lower() for r in templated()]
    for r in load("natural.jsonl"):
        assert not [f for f in frames(generate).values() if re.fullmatch(pattern(f), r["text"])], r
        assert difflib.get_close_matches(r["text"].lower(), made, n=1, cutoff=0.8) == [], r


# --- 3) manifest with checksum ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", FILES)
def test_the_manifest_matches_the_file(name):
    entry, records = manifest()["files"][name], load(name)
    assert entry["sha256"] == hashlib.sha256((DATA / name).read_bytes()).hexdigest()
    assert entry["examples"] == len(records)
    assert entry["labels"] == dict(Counter(r["label"] for r in records))
    assert entry["kinds"] == dict(Counter(r["kind"] for r in records))
    if name != "natural.jsonl":
        assert entry["templates"] == len({r["template_id"] for r in records})


def test_the_manifest_names_every_data_file_and_the_totals():
    found = manifest()
    assert set(found["files"]) == set(FILES) == {p.name for p in DATA.glob("*.jsonl")}
    assert (found["name"], found["templated"], found["natural"]) == ("affect_v1", 300, 50)


def test_build_reproduces_the_committed_files_byte_for_byte(generate, tmp_path):
    returned = generate.build(tmp_path)
    for name in (*FILES, "manifest.json"):
        assert (tmp_path / name).read_bytes() == (DATA / name).read_bytes(), name
    assert returned == manifest()


# --- validate() rejects broken input ----------------------------------------------------------------------------------


@pytest.fixture
def good(generate):
    return copy.deepcopy(generate.templated()), copy.deepcopy(generate.natural())


def test_validate_passes_the_real_data(generate, good):
    assert generate.validate(*good) == []


def _other_split(made):
    made[0]["split"] = "test"


def _no_kind(made):
    for r in made:
        if r["split"] == "val" and r["kind"] == "quoted":
            r["kind"] = "plain"


def _no_label(made):
    for r in made:
        if r["split"] == "test" and r["label"] == "joy":
            r["label"] = "calm"


BROKEN = {
    "one templated sentence short": lambda made, own: made.pop(),
    "one natural sentence too many": lambda made, own: own.append({**own[0], "text": "An extra made-up line."}),
    "unknown label": lambda made, own: made[0].update(label="bored"),
    "unknown natural label": lambda made, own: own[0].update(label=""),
    "unknown mentioned emotion": lambda made, own: own[0].update(mentioned_emotion="bored"),
    "mentioned emotion none": lambda made, own: own[0].update(mentioned_emotion="none"),
    "unknown kind": lambda made, own: made[0].update(kind="poem"),
    "repeated sentence": lambda made, own: made[1].update(text=made[0]["text"].upper()),
    "natural repeats a templated one": lambda made, own: own[0].update(text=made[0]["text"]),
    "template in two splits": lambda made, own: _other_split(made),
    "split without a kind": lambda made, own: _no_kind(made),
    "split without a label": lambda made, own: _no_label(made),
    "unknown split": lambda made, own: [r.update(split="dev") for r in made if r["template_id"] == "plain-01"],
    "empty sentence": lambda made, own: own[0].update(text=""),
}


@pytest.mark.parametrize("what", sorted(BROKEN))
def test_validate_rejects_broken_input(generate, good, what):
    made, own = good
    BROKEN[what](made, own)
    assert generate.validate(made, own), what


def test_build_refuses_invalid_data_and_writes_nothing(generate, tmp_path, monkeypatch):
    monkeypatch.setattr(generate, "templated", list)
    monkeypatch.setattr(generate, "validate", lambda made, own: ["made-up problem"])
    with pytest.raises(ValueError, match="made-up problem"):
        generate.build(tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_a_malformed_natural_line_is_refused(generate, tmp_path):
    broken = tmp_path / "natural.txt"
    broken.write_text("joy | plain | A made-up line with a missing column.\n", encoding="utf-8")
    with pytest.raises(ValueError):
        generate.natural(broken)

"""The labelled memory-action dataset: ground truth, split rules and leakage."""

import re
from collections import Counter

import pytest

from eq_eval.actions import LABELS, SPLITS, build, split_for, write
from eq_eval.generator import SPECS


@pytest.fixture(scope="module")
def examples():
    return build(1)


def norm(text):
    return re.sub(r"\s+", " ", text.casefold()).strip()


def test_every_label_appears_in_every_split(examples):
    seen = {(e.split, e.label) for e in examples}
    assert seen == {(s, label) for s in SPLITS for label in LABELS}


def test_a_template_never_appears_in_two_splits(examples):
    splits = {}
    for e in examples:
        assert splits.setdefault(e.template_id, e.split) == e.split, e.template_id


def test_no_message_text_is_shared_across_splits(examples):
    where = {}
    for e in examples:
        where.setdefault(norm(e.text), set()).add(e.split)
    shared = [t for t, s in where.items() if len(s) > 1]
    assert not shared, shared[:5]


def test_split_sizes_are_reasonable(examples):
    counts = Counter(e.split for e in examples)
    total = len(examples)
    assert counts["train"] > 0.45 * total
    assert counts["val"] > 0.1 * total and counts["test"] > 0.1 * total
    for split in SPLITS:
        per_label = Counter(e.label for e in examples if e.split == split)
        assert min(per_label.values()) >= 30, (split, per_label)


def test_split_rule_covers_all_three_for_pools_of_five():
    assert {split_for(i) for i in range(5)} == set(SPLITS)


def test_ids_are_unique_and_building_is_repeatable(examples):
    assert len({e.example_id for e in examples}) == len(examples)
    assert [(e.text, e.label, e.split) for e in build(1)] == [(e.text, e.label, e.split) for e in examples]
    assert [e.text for e in build(2)] != [e.text for e in examples]


def test_update_and_delete_always_have_the_related_memory_first(examples):
    by_key = {s.key: s for s in SPECS}
    for e in examples:
        if e.label in ("update", "delete"):
            assert e.existing, e
            spec = by_key[e.fact_key]
            marker = spec.own.split("{v}")[0].rstrip()
            assert e.existing[0].startswith(marker), e


def test_updates_change_the_value_and_the_message_carries_the_new_one(examples):
    for e in examples:
        if e.label == "update":
            assert e.value in e.text, e
            assert e.value not in e.existing[0], e


def test_add_never_has_a_stored_memory_of_the_same_kind(examples):
    by_key = {s.key: s for s in SPECS}
    for e in examples:
        if e.label == "add":
            marker = by_key[e.fact_key].own.split("{v}")[0].rstrip()
            assert not any(m.startswith(marker) for m in e.existing), e


def test_same_message_has_different_labels_depending_on_stored_memory(examples):
    labels = {}
    for e in examples:
        if "uncued" in e.tags and e.label in ("add", "update"):
            labels.setdefault(norm(e.text), set()).add(e.label)
    assert any(len(v) == 2 for v in labels.values())  # the hard case is really in the data


def test_other_people_and_questions_are_not_memories(examples):
    for e in examples:
        if "other_person" in e.tags or "question" in e.tags:
            assert e.label == "none"


def test_write_makes_three_files_and_a_manifest(tmp_path, examples):
    manifest = write(examples, tmp_path)
    assert {p.name for p in tmp_path.iterdir()} == {"train.jsonl", "val.jsonl", "test.jsonl", "manifest.json"}
    assert sum(s["examples"] for s in manifest["splits"].values()) == len(examples)


def test_articles_read_as_english(examples):
    for e in examples:
        for text in (e.text, *e.existing):
            assert not re.search(r"\ba [aeiou]", text, re.IGNORECASE), text

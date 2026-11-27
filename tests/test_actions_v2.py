"""Action dataset v2: harder, split by fact type and wording."""

import re

import pytest

from eq_eval.actions import LABELS, SPLITS, write
from eq_eval.actions_v2 import SPECS, TEST_TYPES, VAL_TYPES, build, split_of_type


@pytest.fixture(scope="module")
def examples():
    return build(1)


def norm(text):
    return re.sub(r"\s+", " ", text.casefold()).strip()


def kind_of(memory):
    """Which fact type a stored sentence is about (own paraphrases or the other-person form)."""
    memory = re.sub(r"\ban ([aeiou])", r"a \1", memory)  # undo the dataset's article fix for matching
    for spec in SPECS:
        for form in (*spec.own, spec.other):
            pattern = re.escape(form).replace(r"\{v\}", ".+")
            if re.fullmatch(pattern, memory):
                return spec.key, form == spec.other
    return None, False


def test_every_label_in_every_split(examples):
    assert {(e.split, e.label) for e in examples} == {(s, lab) for s in SPLITS for lab in LABELS}


def test_template_never_in_two_splits(examples):
    splits = {}
    for e in examples:
        assert splits.setdefault(e.template_id, e.split) == e.split


def test_no_text_shared_across_splits(examples):
    where = {}
    for e in examples:
        where.setdefault(norm(e.text), set()).add(e.split)
    assert not [t for t, s in where.items() if len(s) > 1]


def test_fact_types_never_cross_splits(examples):
    for e in examples:
        if e.fact_key:
            spec = next(s for s in SPECS if s.key == e.fact_key)
            assert split_of_type(spec) == e.split
    assert not TEST_TYPES & VAL_TYPES


def test_stored_memories_stay_in_their_split(examples):
    for e in examples:
        for memory in e.existing:
            key, _ = kind_of(memory)
            assert key is not None, memory
            assert split_of_type(next(s for s in SPECS if s.key == key)) == e.split


def test_update_and_delete_with_a_named_slot_have_the_related_memory(examples):
    for e in examples:
        if e.label in ("update", "delete") and e.fact_key:
            kinds = [kind_of(m) for m in e.existing]
            assert (e.fact_key, False) in kinds, e


def test_add_never_has_own_same_kind_memory(examples):
    for e in examples:
        if e.label == "add":
            assert (e.fact_key, False) not in [kind_of(m) for m in e.existing], e


def test_elliptical_update_vs_none_depends_only_on_context(examples):
    by_text = {}
    for e in examples:
        if "elliptical" in e.tags:
            by_text.setdefault(e.text, set()).add(e.label)
    assert any(labels == {"update", "none"} for labels in by_text.values())


def test_replace_style_deletes_are_updates(examples):
    rows = [e for e in examples if "replace_style" in e.tags]
    assert rows and {e.label for e in rows} == {"update"}


def test_forget_talk_is_none(examples):
    rows = [e for e in examples if "forget_talk" in e.tags]
    assert rows and {e.label for e in rows} == {"none"}


def test_related_memory_is_not_always_first(examples):
    firsts = [kind_of(e.existing[0]) == (e.fact_key, False) for e in examples
              if e.label == "update" and len(e.existing) > 1]
    assert any(not f for f in firsts) and any(firsts)


def test_repeatable_and_writes(examples, tmp_path):
    assert [e.text for e in build(1)] == [e.text for e in examples]
    manifest = write(examples, tmp_path)
    assert manifest["examples"] == len(examples)


def test_v2_1_relabels_only_untargeted_elliptical_changes_as_add():
    from eq_eval.actions_v2 import build_v2_1

    old, new = build(1), build_v2_1(1)
    assert [e.text for e in old] == [e.text for e in new]
    assert [e.existing for e in old] == [e.existing for e in new]
    changed = [(o, n) for o, n in zip(old, new, strict=True) if o.label != n.label]
    assert changed and all("no_target" in o.tags and o.label == "none" and n.label == "add" for o, n in changed)
    assert len(changed) == sum("no_target" in e.tags for e in old)

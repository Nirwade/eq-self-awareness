"""Reranker and NLI wrappers: real local models, skipped when the downloads are not present."""

import numpy as np
import pytest

from eq_eval.pair_signals import NLI_FILE, NLI_LABELS, Nli, Reranker

pytestmark = pytest.mark.skipif(not NLI_FILE.exists(), reason="NLI model not downloaded (data/models)")


@pytest.fixture(scope="module")
def nli():
    return Nli()


@pytest.fixture(scope="module")
def reranker():
    try:
        return Reranker()
    except Exception as error:  # noqa: BLE001  model files missing and no network
        pytest.skip(f"reranker unavailable: {error}")


def test_nli_label_order_is_the_models():
    assert NLI_LABELS == ("contradiction", "entailment", "neutral")


def test_nli_probabilities_have_the_right_shape_and_sum_to_one(nli):
    p = nli.probabilities(["My dog is called Luna."] * 3, ["My dog is called Rocky.", "I like jazz.", "My dog is Luna."])
    assert p.shape == (3, 3)
    assert np.allclose(p.sum(1), 1.0, atol=1e-4)


def test_nli_replaced_value_is_contradiction_and_repeat_is_entailment(nli):
    p = nli.probabilities(["My sister Meera lives in Oslo."] * 2,
                          ["My sister Meera lives in Lima.", "My sister Meera lives in Oslo."])
    assert NLI_LABELS[int(p[0].argmax())] == "contradiction"
    assert NLI_LABELS[int(p[1].argmax())] == "entailment"


def test_nli_empty_input_returns_empty_array(nli):
    assert nli.probabilities([], []).shape == (0, 3)


def test_nli_batches_give_the_same_answer_as_single_calls(nli):
    premises = ["I drive a red car."] * 5
    hypotheses = [f"My car is {c}." for c in ("green", "red", "blue", "black", "white")]
    together = nli.probabilities(premises, hypotheses, batch=2)
    alone = np.vstack([nli.probabilities([a], [b]) for a, b in zip(premises, hypotheses, strict=True)])
    assert np.allclose(together, alone, atol=1e-3)


def test_nli_is_deterministic(nli):
    a = nli.probabilities(["I play the cello."], ["I play the flute."])
    b = nli.probabilities(["I play the cello."], ["I play the flute."])
    assert np.array_equal(a, b)


def test_reranker_scores_a_related_memory_above_an_unrelated_one(reranker):
    related, unrelated = reranker.scores("My sister lives in Lima.", ["My sister Meera lives in Oslo.", "I drive a red car."])
    assert related > unrelated


def test_reranker_with_no_memories_returns_an_empty_list(reranker):
    assert reranker.scores("anything", []) == []

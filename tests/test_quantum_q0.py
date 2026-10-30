"""Q0: the simulator agrees with textbook results. Skipped unless the quantum group is installed."""

import math

import pytest

pytest.importorskip("pennylane")
torch = pytest.importorskip("torch")

from eq_quantum.fundamentals import (
    SQRT2,
    X,
    Z,
    bell_pair,
    chsh,
    correlator,
    product_state,
    rotation_expectation,
    single_qubit_expectation,
)


def test_bell_pair_measurements_always_agree_but_each_alone_is_a_coin_flip():
    assert correlator(bell_pair, Z, Z) == pytest.approx(1.0)  # always the same result
    assert correlator(bell_pair, X, X) == pytest.approx(1.0)
    assert single_qubit_expectation(bell_pair, Z, 0) == pytest.approx(0.0)  # 50 / 50 alone
    assert single_qubit_expectation(bell_pair, Z, 1) == pytest.approx(0.0)


def test_chsh_entangled_pair_beats_the_classical_limit():
    assert chsh(bell_pair) == pytest.approx(2 * SQRT2, abs=1e-9)
    assert chsh(bell_pair) > 2


def test_chsh_product_state_stays_within_the_classical_limit():
    assert abs(chsh(product_state)) == pytest.approx(SQRT2, abs=1e-9)
    assert abs(chsh(product_state)) <= 2


def test_without_entanglement_a_qubits_output_ignores_the_other_qubit():
    """The property behind the Q3 ablation: with no entangling gate, one qubit's expected
    value is the same whatever happens to the other."""
    import pennylane as qml

    def run(angle_b):
        device = qml.device("default.qubit", wires=2)

        @qml.qnode(device)
        def circuit():
            qml.RY(0.7, wires=0)
            qml.RY(angle_b, wires=1)
            return qml.expval(qml.PauliZ(0))

        return float(circuit())

    assert run(0.0) == pytest.approx(run(2.1))


def test_entangling_gate_lets_one_qubit_depend_on_the_other():
    import pennylane as qml

    def run(angle_b):
        device = qml.device("default.qubit", wires=2)

        @qml.qnode(device)
        def circuit():
            qml.RY(angle_b, wires=1)
            qml.CNOT(wires=[1, 0])  # qubit 1 now controls qubit 0
            return qml.expval(qml.PauliZ(0))

        return float(circuit())

    assert run(0.0) != pytest.approx(run(2.1))


def test_gradient_through_the_circuit_matches_calculus_and_finite_differences():
    theta = torch.tensor(0.6, dtype=torch.float64, requires_grad=True)
    value = rotation_expectation(theta, torch)
    value.backward()
    assert value.item() == pytest.approx(math.cos(0.6))
    assert theta.grad.item() == pytest.approx(-math.sin(0.6))
    eps = 1e-6
    finite = (rotation_expectation(0.6 + eps, torch) - rotation_expectation(0.6 - eps, torch)) / (2 * eps)
    assert theta.grad.item() == pytest.approx(finite.item(), abs=1e-6)


def test_same_inputs_give_identical_results_twice():
    assert chsh(bell_pair) == chsh(bell_pair)
    assert rotation_expectation(0.3, torch).item() == rotation_expectation(0.3, torch).item()

"""Q0 fundamentals: simulated qubits, entanglement, gradients. Noiseless, local, exact.

Each function is a small experiment with a known right answer, so we can check that the
simulator and our understanding agree before building anything on top of them.
"""

from __future__ import annotations

import math

import numpy as np
import pennylane as qml

Z = np.array([[1, 0], [0, -1]], dtype=complex)
X = np.array([[0, 1], [1, 0]], dtype=complex)
SQRT2 = math.sqrt(2)


def bell_pair() -> None:
    """Hadamard on qubit 0, then CNOT: the two-qubit state (|00> + |11>) / sqrt(2)."""
    qml.Hadamard(wires=0)
    qml.CNOT(wires=[0, 1])


def product_state() -> None:
    """Two qubits left independent (both |0>): no entanglement."""


def correlator(prepare, a: np.ndarray, b: np.ndarray) -> float:
    """Expected value of measuring observable `a` on qubit 0 and `b` on qubit 1, multiplied."""
    device = qml.device("default.qubit", wires=2)

    @qml.qnode(device)
    def circuit():
        prepare()
        return qml.expval(qml.Hermitian(a, wires=0) @ qml.Hermitian(b, wires=1))

    return float(circuit())


def single_qubit_expectation(prepare, observable: np.ndarray, wire: int) -> float:
    device = qml.device("default.qubit", wires=2)

    @qml.qnode(device)
    def circuit():
        prepare()
        return qml.expval(qml.Hermitian(observable, wires=wire))

    return float(circuit())


def chsh(prepare) -> float:
    """CHSH value S = E(a0,b0) + E(a0,b1) + E(a1,b0) - E(a1,b1).

    Any model where each qubit has its own fixed properties gives |S| <= 2.
    An ideal Bell pair with these measurement choices gives 2 * sqrt(2), about 2.83.
    """
    a0, a1 = Z, X
    b0, b1 = (Z + X) / SQRT2, (Z - X) / SQRT2
    return (
        correlator(prepare, a0, b0) + correlator(prepare, a0, b1)
        + correlator(prepare, a1, b0) - correlator(prepare, a1, b1)
    )


def rotation_expectation(theta, torch):
    """RY(theta) on one qubit, then <Z>. The exact answer is cos(theta)."""
    device = qml.device("default.qubit", wires=1)

    @qml.qnode(device, interface="torch", diff_method="backprop")
    def circuit(angle):
        qml.RY(angle, wires=0)
        return qml.expval(qml.PauliZ(0))

    return circuit(torch.as_tensor(theta, dtype=torch.float64))

"""Q0 learning task: a Bell pair without and with an entangling gate, then CHSH.

Run: uv run --group quantum python experiments/quantum/q0_bell_tasks.py
"""

import json
from pathlib import Path

import numpy as np
import pennylane as qml

from eq_quantum.fundamentals import SQRT2, X, Z, chsh, correlator

dev = qml.device("default.qubit", wires=2)


def without_cnot():
    """Hadamard on each qubit separately. Both qubits are in superposition, but independent."""
    qml.Hadamard(wires=0)
    qml.Hadamard(wires=1)


def with_cnot():
    """Hadamard on qubit 0, then CNOT(0 -> 1): the qubits are now tied together."""
    qml.Hadamard(wires=0)
    qml.CNOT(wires=[0, 1])


@qml.qnode(dev)
def state(prepare):
    prepare()
    return qml.state()


@qml.qnode(dev)
def probabilities(prepare):
    prepare()
    return qml.probs(wires=[0, 1])


def show(name, prepare):
    print(f"\n=== {name} ===")
    print(qml.draw(lambda: prepare())())
    print("state vector [|00>,|01>,|10>,|11>]:", np.round(state(prepare), 3))
    print("probabilities                     :", np.round(probabilities(prepare), 3))
    # Entanglement check: if the qubits are independent, <ZZ> = <Z0><Z1>. Entangled breaks this.
    z0 = correlator(lambda: (prepare(),), Z, np.eye(2))
    z1 = correlator(lambda: (prepare(),), np.eye(2), Z)
    zz = correlator(prepare, Z, Z)
    xx = correlator(prepare, X, X)
    print(f"<Z0>={z0:+.3f}  <Z1>={z1:+.3f}  <Z0 Z1>={zz:+.3f}  (independent would give {z0 * z1:+.3f})")
    print(f"<X0 X1>={xx:+.3f}")
    s = chsh(prepare)
    print(f"CHSH S = {s:.4f}   (classical limit 2, quantum maximum {2 * SQRT2:.4f})")
    return {"probabilities": [round(float(p), 6) for p in probabilities(prepare)],
            "ZZ": zz, "XX": xx, "CHSH": s}


results = {
    "without_cnot": show("Task 1: Hadamards only, no entangling gate", without_cnot),
    "with_cnot": show("Task 2: Hadamard + CNOT", with_cnot),
}
Path("experiments/quantum/q0_bell_tasks.json").write_text(json.dumps(results, indent=1))

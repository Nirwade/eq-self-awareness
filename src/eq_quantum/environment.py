"""Q0 environment check: versions, hardware, whether the Mac GPU (MPS) can run the circuit, and speed.

Run:  uv run --group quantum python -m eq_quantum.environment
Writes experiments/quantum/q0_environment.json so the result is a recorded, repeatable fact (Q4).
"""

from __future__ import annotations

import json
import platform
import time
from pathlib import Path

import pennylane as qml
import torch

N_QUBITS = 4
BATCH = 64
LAYERS = 2
REPEATS = 10


def _circuit(entangle: bool):
    device = qml.device("default.qubit", wires=N_QUBITS)

    @qml.qnode(device, interface="torch", diff_method="backprop")
    def circuit(inputs, weights):
        qml.AngleEmbedding(inputs, wires=range(N_QUBITS), rotation="Y")
        for layer in range(LAYERS):
            for wire in range(N_QUBITS):
                qml.RY(weights[layer, wire], wires=wire)
            if entangle:
                for wire in range(N_QUBITS):
                    qml.CNOT(wires=[wire, (wire + 1) % N_QUBITS])
        return [qml.expval(qml.PauliZ(w)) for w in range(N_QUBITS)]

    return circuit


def time_circuit(entangle: bool, device: str = "cpu", dtype=torch.float64) -> dict:
    """Forward + backward on a batch, averaged. Returns seconds per batch or the error."""
    try:
        circuit = _circuit(entangle)
        torch.manual_seed(0)
        inputs = torch.rand(BATCH, N_QUBITS, dtype=dtype, device=device)
        weights = torch.rand(LAYERS, N_QUBITS, dtype=dtype, device=device, requires_grad=True)
        circuit(inputs, weights)  # warm up
        start = time.perf_counter()
        for _ in range(REPEATS):
            out = torch.stack(circuit(inputs, weights)).sum()
            out.backward()
        return {"seconds_per_batch": round((time.perf_counter() - start) / REPEATS, 5)}
    except Exception as error:  # noqa: BLE001  the point is to record what fails
        return {"error": f"{type(error).__name__}: {str(error)[:200]}"}


def mps_report() -> dict:
    report = {"built": torch.backends.mps.is_built(), "available": torch.backends.mps.is_available()}
    if not report["available"]:
        return report
    for dtype in (torch.float32, torch.complex64, torch.complex128):
        try:
            tensor = torch.ones(4, 4, dtype=dtype, device="mps")
            _ = tensor @ tensor
            report[str(dtype)] = "ok"
        except Exception as error:  # noqa: BLE001
            report[str(dtype)] = f"{type(error).__name__}: {str(error)[:120]}"
    return report


def main() -> dict:
    result = {
        "python": platform.python_version(),
        "machine": platform.machine(),
        "platform": platform.platform(),
        "torch": torch.__version__,
        "pennylane": qml.__version__,
        "circuit": f"{N_QUBITS} qubits, AngleEmbedding(RY), {LAYERS} layers of RY"
                   f" + CNOT ring, <Z> on each qubit, batch {BATCH}, backprop",
        "mps": mps_report(),
        "seconds_per_batch_cpu_entangled": time_circuit(True),
        "seconds_per_batch_cpu_no_entanglement": time_circuit(False),
        "circuit_on_mps_entangled_float32": (
            time_circuit(True, "mps", torch.float32) if torch.backends.mps.is_available() else "no mps"
        ),
    }
    out = Path("experiments/quantum/q0_environment.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()

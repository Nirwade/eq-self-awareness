# Inbox: Shashi's quantum notes (verbatim)

Pasted by Shashi on 2026-10-30 as reference for the quantum workstream. Saved word for word, not edited. Review comments are in `docs/context/project/QUANTUM_WORKSTREAM.md`, section 8.

---

What is quantum entanglement? 
Imagine two particles that share one combined quantum state, When you measure one particle, the result is correlated with what you can measure on the other, even if they are far apart
Einstein called this spooky action at a distance.

* Qubit = Quantum bit: the quantum version of a computer bit.
* Superposition = Many possibilities: one qubit can hold a combination of 0 and 1.
* Entanglement = Connected states: two particles share a combined quantum state.
* Quantum gates = Controls: operations that change quantum states
* Measurement = One observed result: you read out a classical result.

Remember this sentence:
Superposition gives quantum computers possibilities; entanglement connects qubits; quantum gates manipulate their states; measurement gives the result.

Manipulate = Change or control something
Exponentially = Growing by multiplying, rather than adding
Complex data states = Combinations of possible 0 and 1 states
Simultaneously = At the same time

Hybrid quantum-classical AI model combines both:

* A normal computer handles most of the AI work = Normal AI (PyTorch) (Reads text and converts it into numbers)
* A quantum circuit handles a small part of the calculations = Quantum circuit = Processes a small part using qubits and quantum operations
* The results are passed back to the normal computer = Normal AI (PyTorch) = Uses the quantum circuit's output to continue its calculation
Why combine them? Researchers want to investigate whether quantum circuits can help certain AI calculations represent complicated relationships or solve particular problems more effectively.


Quantum AI ?
Quantum: related to the behavior of very small physical systems, such as electrons and photons.
AI: software that learns patterns from data.
Quantum AI: using quantum-computing methods as part of AI systems

What is entanglement?
Normally, knowing the result of one does not tell you anything necessary about the other.
Entangled qubits are different: their measurement results can have special correlations that cannot be explained by ordinary independent properties.
In quantum AI, researchers can create entanglement between qubits inside a circuit.
Why? It lets the circuit represent relationships between multiple qubits, rather than treating each one independently.

What is a hybrid quantum-classical architecture?

1. Hybrid = combination of two different things.
2. Classical = ordinary computer processing.
3. Quantum = quantum-computing processing.
4. Architecture = the design or structure of a system.

A system where an ordinary computer and a quantum circuit work together.
What is an embedding? words to vectors/numbers
PyTorch can create and process these embeddings before passing selected information into a quantum circuit.

4. What is a Variational Quantum Circuit (VQC)?

1. Variational = adjustable.
2. Quantum = uses qubits.
3. Circuit = a sequence of operations.

A VQC is a quantum circuit containing adjustable settings that can be changed during training
Think of it like a machine with knobs. You adjust the knobs, run the machine, check the result, and adjust again

How does it work?

1. Start with qubits.
2. Put information into their quantum states.
3. Apply quantum gates to change those states.
4. Entangle some qubits.
5. Measure the qubits.
6. Get numerical results.
7. Compare those results with the desired output.
8. Adjust the circuit's settings and repeat.

The adjustable settings are called parameters

What is a quantum gate?
A quantum gate is an operation that changes the state of a qubit or multiple qubits.
Examples:

* Rotation gate: rotates a qubit's state.
* Entangling gate: creates entanglement between qubits.
* The circuit combines these operations to process information.

What are PennyLane, Qiskit and TorchQuantum?
These are software tools, they help programmers build and experiment with quantum circuits
PennyLane = Helps build quantum circuits and connect them with machine-learning tools such as PyTorch.
Qiskit = Helps programmers create, simulate and run quantum circuits, including on supported quantum hardware.
TorchQuantum = A framework designed to connect quantum circuit operations with PyTorch-style machine learning workflows.

What does local simulation on your Mac mean?
means using an ordinary computer to imitate how a quantum circuit behaves mathematically.
you can write a program that describes:

* 4 qubits.
* Quantum gates.
* Entanglement.
* Measurement.

Your Mac calculates what the simulated quantum system should do.

What does noiseless mean?
Real quantum computers can experience errors due to environmental noise and imperfect operations, A noiseless simulator assumes error-free operations, It helps test theoretical (learning/testing) concepts, but may not reflect what a real quantum computer can achieve.

the complete process (only for text classifier)
Hybrid quantum AI workflow
Step 1. Input text
"I really enjoyed this movie."
Step 2. PyTorch embeddings
Convert the sentence into numbers.
Step 3. Quantum circuit (VQC)
Encode selected numbers into qubits, apply gates and entanglement.
Step 4. Measure
Convert quantum measurement results into numbers.
Step 5. PyTorch prediction
Use the results to classify the sentence.
Step 6. Evaluate
Check whether the prediction is correct and adjust trainable parameters.

Summary:
A hybrid quantum AI model uses a normal AI model to handle most of the work, sends selected information through a small adjustable quantum circuit, and uses the circuit's output to continue the AI calculation.



1. How it works on a standard Mac
Instead of using physical quantum hardware, frameworks like PennyLane or TorchQuantum simulate quantum bits (qubits) and entanglement mathematically using state-vector linear algebra directly on your Mac.
In a Hybrid Quantum-Classical Transformer (like QuantFormer or Quantum-GPT):

1. Classical Layers (PyTorch on your Mac): Handle the heavy lifting—tokenization, text embeddings, and final output probability projection.
2. Quantum Layer (PennyLane / VQC): A small 4-to-8 qubit Variational Quantum Circuit (VQC) replaces a single internal mechanism (like one self-attention head or a bottleneck feed-forward layer). Entangling gates (e.g., CNOT gates) manipulate the qubits to calculate non-linear state representations.
3. Backpropagation: PyTorch calculates gradients through both the classical PyTorch layers and the simulated quantum circuit using automatic differentiation.

Because simulating 4 to 12 qubits requires very little RAM, any standard Apple Silicon Mac (M1/M2/M3/M4) handles these hybrid simulations smoothly.


Tools used for BOTH Classical & Quantum AI:

* PyTorch with MPS Acceleration: Essential for Quantum AI. PennyLane integrates directly with PyTorch via torch.nn.Module. Your Mac's GPU (device="mps") accelerates the classical layers and tensor operations surrounding the quantum circuit.
* Self-Improving Evaluation Loop: Applies to both. Whether training classical models or quantum circuits, an automated script runs benchmark tests (measuring training loss or accuracy) to verify if adding new entangling gates or parameters actually improves the model.


Tools strictly for Classical AI (not Quantum):

* Ollama & GGUF Quantization: These are strictly for running classical local LLMs (like Llama 3 or Qwen) on your Mac to act as your local AI coding assistant or autonomous agent harness. They do not run quantum computations.

If you want to build a small Hybrid Quantum-Classical model on your Mac today, you only need:

1. Python 3.10+
2. PyTorch (pip install torch) — runs classical layers with MPS acceleration.

	•		3.	PennyLane (pip install pennylane pennylane-sf) — adds quantum circuit layers (qml.qnode) into standard PyTorch nn.Module networks.

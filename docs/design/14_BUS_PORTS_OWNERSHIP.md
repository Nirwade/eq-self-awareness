# Bus contract, service ports and data ownership (T-S1-03)

Status: written by Claude for T-S1-03; checked by `tests/test_bus_ports.py`. Code: `src/eq_core/bus.py`, `ports.py`, `adapters.py`.

## 1. Bus contract (the rules every module can rely on)

1. **Delivery order.** `Bus.publish` delivers the first signal, then everything it causes, first in, first out (breadth first). For one signal, modules are asked in the order they were registered. A module's output signals keep the order it returned them in. The list that `publish` returns is exactly that order.
2. **Who receives what.** A module only receives kinds listed in its `accepts`. A signal nobody accepts is kept in the returned list and goes nowhere. `Bus.routing_table()` shows kind -> receivers in delivery order.
3. **Errors are signals.** If a module's `handle` raises, or returns anything other than a list of signals, then:
   - that module produces nothing for that signal (no partial output),
   - the bus emits one `bus.error` signal with `module`, `failed_signal_id`, `failed_signal_kind` and `error_type`,
   - every other module still gets its turn.
   A module may accept `bus.error` to react. A `BusError` raised inside a module is an ordinary module failure too. A module that fails while handling `bus.error` is recorded (another `bus.error` appears in the returned list) but that error is not delivered again, so there are no error storms. The error never carries the exception message, because the text can contain what a person wrote.
4. **Loops.** A chain longer than `max_hops` makes the bus itself raise `BusError`. That is a wiring fault, not one module's fault, so it stops the publish.
5. `KeyboardInterrupt` and `SystemExit` are never caught.
6. **History.** The bus keeps the newest `history_limit` (module, signal) pairs, including errors (source `bus`). An error signal has the failed signal's timestamp.

## 2. Service ports

A port is a small interface a module uses to reach a service it does not own. A port uses plain types and imports no other `eq_` package.

| Port | Operations | Real service behind it | Adapters |
|---|---|---|---|
| `MemoryPort` | `remember(text, kind, source, actor)`, `recall`, `forget(id, reason, actor)`, `count` | `eq_memory.MemoryService` (M06) | `MemoryServiceAdapter` (real, SQLite store), `InMemoryMemory` (tests, stand-in) |

Rules the port keeps (both adapters, tested with the same cases): same wording (case, spacing, end punctuation ignored) and same kind is stored once; deleted memories are not recalled and do not count; kind, source, actor and delete reason must be from the fixed lists in `ports.py`; the AI (`actor="llm"`) cannot store its own output as the user's memory (`source="user"`). A broken rule raises `MemoryRuleError`. Callers must pass the real actor: the default is `system`, so a module handling AI output must pass `llm` or the AI rule cannot apply.

The real adapter passes everything to `eq_memory.MemoryService`, which keeps owning the rules (audit rows, versions, evidence). `InMemoryMemory` repeats only the rules listed above, not every rule inside the memory package.

`adapters.py` is the one file in `eq_core` allowed to know `eq_memory`, and it imports it only inside functions.

## 3. Data ownership table

Rule: the owner is the only writer. Everyone else reads or asks through a port or a bus signal.

| Data | Owner (package) | Others reach it through |
|---|---|---|
| Signals, links, bus history, clock, uncertainty | `eq_core` | direct import (shared atoms) |
| Memory records, versions, evidence links, uses, labels, embeddings, memory audit rows | `eq_memory` | `MemoryPort` |
| Person claims, claim evidence, claim history (tables created by `eq_memory` migration 0008, one file per memory area) | `eq_person` | `PersonModel` |
| Consent grants, revocations, the consent log, training-manifest candidate rows | `eq_consent` | `ConsentLedger.check` and `TrainingManifestGate` |
| Safety verdicts, safety state, safety rules and wording | `eq_safety` | the gate function and its result object |
| Self-awareness steps (observe, recognise, analyse, evaluate, adjust) and their messages | `eq_self` | bus signals |
| Model client and layer settings | `eq_layer` | its client interface |
| Evaluation scenarios, runs and scores | `eq_eval` | files under its own folder |
| Chat screens, commands and display state | `eq_ui` | nothing reads it back |
| Quantum experiments | `eq_quantum` | nothing (isolated) |
| Corpus and pipeline data (separate project) | `ai_data_worker` | nothing (no EQ package depends on it) |

## 4. Package import boundary (checked by test)

| Package | May import | Notes |
|---|---|---|
| `ai_data_worker` | nothing from `eq_` | separate project |
| `eq_consent` | `eq_core` | clock only |
| `eq_core` | nothing | `adapters.py` may import `eq_memory`, lazily |
| `eq_layer` | nothing | |
| `eq_memory` | nothing | memory knows no other package |
| `eq_quantum` | nothing | isolated |
| `eq_person` | `eq_memory` | uses the memory store and its turn log; SQL only in `eq_person/repo.py` |
| `eq_safety` | `eq_consent`, `eq_core` | consent: only the crisis lookup permission (D-090) |
| `eq_self` | `eq_core` | |
| `eq_eval` | `eq_layer`, `eq_memory` | outer layer: runs scenarios |
| `eq_ui` | `eq_core`, `eq_layer`, `eq_memory`, `eq_safety` | outer layer: composes the parts |

A new package under `src/` fails `tests/test_bus_ports.py` until it is added here and to `ALLOWED_IMPORTS` in that test.

## 5. Not covered by this task

- Only the memory port exists. Ports for the person model, graph and others are added when those modules are built.
- The `eq_ui` and `eq_eval` direct imports of `eq_memory` are existing and allowed here; moving them behind `MemoryPort` is future work.

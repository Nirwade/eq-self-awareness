"""Module (cell) and Bus (synapse). Modules never call each other; they exchange signals on a bus.

Bus contract (T-S1-03; the same text is in docs/design/14_BUS_PORTS_OWNERSHIP.md):

1. Delivery order. `publish` delivers the first signal, then everything it causes, first in, first out
   (breadth first). For one signal, modules are asked in the order they were registered. Output signals
   keep the order the module returned them in. The list `publish` returns is exactly that order.
2. A module only receives kinds listed in its `accepts`. A signal nobody accepts is kept and goes nowhere.
3. Errors. If `handle` raises an exception, or returns something that is not a list of signals, the module
   produces nothing for that signal, the bus emits one `bus.error` signal, and every other module still
   gets its turn. An error is a signal: modules may accept `bus.error` to react to it. A module that fails
   while handling `bus.error` is recorded but does not cause another `bus.error` (no error storms).
   The error signal carries the module name, the failing signal's id and kind, and the exception type.
   It never carries the exception message, because that text can contain what a person wrote.
4. Loops. A chain longer than `max_hops` makes the bus itself raise `BusError`. That is a fault in how modules
   are wired, not in one module, so it stops the publish instead of becoming a signal. (A `BusError` raised
   inside a module's `handle` is an ordinary module failure and becomes a `bus.error` signal.)
5. `KeyboardInterrupt` and `SystemExit` are never caught.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import deque

from eq_core.signal import Signal

ERROR_KIND = "bus.error"


class BusError(Exception):
    pass


class Module(ABC):
    """A cell: receives signals it accepts (dendrite), processes them (body), emits signals (axon)."""

    name: str = "module"
    accepts: tuple[str, ...] = ()

    @abstractmethod
    def handle(self, signal: Signal) -> list[Signal]: ...


class Bus:
    def __init__(self, max_hops: int = 32, history_limit: int = 100) -> None:
        if history_limit < 1:
            raise ValueError("history_limit must be at least 1")
        self._modules: list[Module] = []
        self._max_hops = max_hops
        self._history: deque[tuple[str, Signal]] = deque(maxlen=history_limit)

    @property
    def history(self) -> list[tuple[str, Signal]]:
        """The most recent (module name or "bus", signal) pairs, oldest first. Older ones are dropped."""
        return list(self._history)

    def register(self, module: Module) -> None:
        if any(m.name == module.name for m in self._modules):
            raise BusError(f"module {module.name!r} already registered")
        self._modules.append(module)

    def routing_table(self) -> dict[str, list[str]]:
        """Which modules receive each kind, in delivery order. Kinds nobody accepts are not listed."""
        table: dict[str, list[str]] = {}
        for module in self._modules:
            for kind in module.accepts:
                table.setdefault(kind, []).append(module.name)
        return table

    def publish(self, signal: Signal) -> list[Signal]:
        """Deliver a signal and everything it causes. Returns every signal in the order it appeared."""
        seen: list[Signal] = [signal]
        self._history.append(("bus", signal))
        queue: deque[tuple[Signal, int]] = deque([(signal, 0)])
        while queue:
            current, hops = queue.popleft()
            for module in self._modules:
                if current.kind not in module.accepts:
                    continue
                if hops + 1 > self._max_hops:
                    raise BusError("signal chain too long; possible loop")
                outputs, failure = self._run(module, current)
                if failure is not None:  # the module failed: say so, carry on with the others
                    error = self._error_signal(module, current, failure)
                    seen.append(error)
                    self._history.append(("bus", error))
                    if current.kind != ERROR_KIND:
                        queue.append((error, hops + 1))
                    continue
                for out in outputs:
                    seen.append(out)
                    self._history.append((module.name, out))
                    queue.append((out, hops + 1))
        return seen

    @staticmethod
    def _run(module: Module, signal: Signal) -> tuple[list[Signal], str | None]:
        """(outputs, None) on success, or ([], reason) if the module raised or returned a bad value."""
        try:
            outputs = module.handle(signal)
        except Exception as exc:  # noqa: BLE001 - any module failure must become a signal, not stop the bus
            return [], type(exc).__name__
        if not isinstance(outputs, list) or not all(isinstance(o, Signal) for o in outputs):
            return [], "InvalidOutput"
        return outputs, None

    @staticmethod
    def _error_signal(module: Module, failed: Signal, reason: str) -> Signal:
        return Signal(
            ERROR_KIND,
            payload={
                "module": module.name,
                "failed_signal_id": failed.id,
                "failed_signal_kind": failed.kind,
                "error_type": reason,
            },
            source="bus",
            timestamp=failed.timestamp,
        )

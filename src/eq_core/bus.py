"""Module (cell) and Bus (synapse). Modules never call each other; they exchange signals on a bus."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import deque

from eq_core.signal import Signal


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
                for out in module.handle(current):
                    seen.append(out)
                    self._history.append((module.name, out))
                    queue.append((out, hops + 1))
        return seen

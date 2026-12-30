"""The five modules joined on the shared bus: input -> observed -> recognized -> analyzed -> evaluated -> adjusted."""

from __future__ import annotations

from dataclasses import replace

from eq_core import Bus, Clock, Module, Signal
from eq_self import adjust, analyze, evaluate, observe, recognize
from eq_self.record import PastEstimate, SelfRecord


class _Stage(Module):
    def __init__(self, name: str, accepts: str, emits: str, fn, on_failure) -> None:
        self.name, self.accepts, self._emits, self._fn = name, (accepts,), emits, fn
        self._on_failure = on_failure

    def handle(self, signal: Signal) -> list[Signal]:
        try:
            record = self._fn(signal.payload["record"], signal.payload)
        except Exception as exc:
            self._on_failure(exc)  # the bus turns the failure into a signal; the pipeline re-raises this error
            raise
        return [Signal(self._emits, {**signal.payload, "record": record}, source=self.name,
                       timestamp=signal.timestamp)]


class SelfAwarenessPipeline:
    """Not thread-safe and not re-entrant: one instance runs one input at a time (it remembers a stage failure)."""

    def __init__(self, clock: Clock | None = None) -> None:
        self.clock = clock
        self.bus = Bus()
        self._failure: Exception | None = None
        stages = [
            ("observe", "input", "observed",
             lambda r, p: observe.run(r, p["text"], p.get("context"), p.get("memories"), p.get("now", 0))),
            ("recognize", "observed", "recognized", lambda r, p: recognize.run(r)),
            ("analyze", "recognized", "analyzed", lambda r, p: analyze.run(r)),
            ("evaluate", "analyzed", "evaluated", lambda r, p: evaluate.run(r, p["patterns"])),
            ("adjust", "evaluated", "adjusted", lambda r, p: adjust.run(r, p["careful"])),
        ]
        for name, accepts, emits, fn in stages:
            self.bus.register(_Stage(name, accepts, emits, fn, self._remember_failure))

    def _remember_failure(self, exc: Exception) -> None:
        if self._failure is None:
            self._failure = exc

    def run(self, text: str, context: dict[str, str] | None = None, memories: list[str] | None = None,
            history: list[PastEstimate] | None = None, now: int | None = None,
            patterns: frozenset[str] = frozenset(), careful: bool = False) -> SelfRecord:
        """`now` comes from the injected clock unless given (without a clock: 0). `patterns` are the states the person
        model holds as ongoing (`eq_person.confirmed_feelings`); without them nothing is a pattern."""
        if now is None:
            now = self.clock.now_ms() if self.clock else 0
        start = replace(SelfRecord(), history=tuple(history or ()))
        payload = {"record": start, "text": text, "context": context, "memories": memories,
                   "now": now, "patterns": patterns, "careful": careful}
        self._failure = None
        signals = self.bus.publish(Signal("input", payload, source="user", timestamp=now))
        if self._failure is not None:  # a stage failed: a pipeline cannot skip a step, so stop with its error
            failure, self._failure = self._failure, None
            raise failure
        final = signals[-1]
        if final.kind != "adjusted":
            raise RuntimeError("pipeline stopped before the Adjust step")
        return final.payload["record"]

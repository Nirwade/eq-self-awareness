"""Conditions compared in the experiment (C-26, C-27, C-32).

plain         Llama alone: sees only the question, no earlier conversation.
full_history  Llama with the whole earlier conversation in the prompt.
layer         Llama plus the EQ layer. Not built yet (milestone M2).
"""

from __future__ import annotations

from typing import Protocol

from eq_eval.scenario import Scenario


class Chat(Protocol):
    def chat(self, messages: list[dict[str, str]], system: str | None = None): ...


SYSTEM = "You are a helpful personal assistant. Answer briefly."


def plain(scenario: Scenario, llm: Chat) -> str:
    return llm.chat([{"role": "user", "content": scenario.probe}], system=SYSTEM).text


def full_history(scenario: Scenario, llm: Chat) -> str:
    messages = [{"role": t.role, "content": t.text} for t in scenario.turns]
    messages.append({"role": "user", "content": scenario.probe})
    return llm.chat(messages, system=SYSTEM).text


def layer(scenario: Scenario, llm: Chat) -> str:
    raise NotImplementedError("The EQ layer is built in milestone M2")


CONDITIONS = {"plain": plain, "full_history": full_history, "layer": layer}

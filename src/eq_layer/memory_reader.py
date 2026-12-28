"""What the write path asks the local model (M08 step 1). The only place it is asked."""

from __future__ import annotations

import json

REQUEST = (  # the question, asked two ways (D-115)
    "You are the memory gate of a personal assistant. You read one message the person wrote. Decide whether they are "
    "asking you to change what you KNOW or USE about their own life.\n"
    '{"request": "forget"}: they want you to erase something about them that you remember.\n'
    '{"request": "limit"}: they want you to stop using or mentioning something about them or their life.\n'
    '{"request": null}: everything else. That includes: how you should write or format answers (length, tone, words, '
    "lists); correcting you or changing their mind about a suggestion; editing a text, list, plan or recipe; questions "
    "about how to delete, remove, stop or undo something on a computer, phone or in the world; what they or other "
    "people did, forgot, removed or gave up; new facts and changes in their life; thanks, greetings and agreement.\n"
    "If you are not sure, the answer is null. Reply with JSON only."
)
REQUEST_AGAIN = (
    "You read one message a person wrote to their assistant. Is it asking the assistant to forget or erase something "
    'it knows about them, or to limit how it uses something? Reply with JSON only: {"request": "forget"}, '
    '{"request": "limit"} or {"request": null}. Most messages are neither: thanks, greetings, questions, news and '
    'complaints about your answer are all null. Only answer "forget" or "limit" when the person clearly asks you to '
    'drop something you know about them, or to stop using or mentioning it. Saying that something in their life ended '
    'or changed is not a request.'
)
CANDIDATES = (
    "You read one message a person wrote to their assistant and list the facts it states. Reply with a JSON list "
    'only. Each item has exactly these keys: "subject" ("user" if the fact is about the writer, otherwise "other"), '
    '"slot" (two or three lower-case words naming the kind of fact), "value" (copied word for word from the '
    'message), "durable" (true if it is a lasting fact or plan, false for a passing remark, question or request), '
    '"time" (the time words in the message, or ""). "slot" is one string, never a list. A time on its own is not a '
    'fact: put it in "time". If there is no fact, reply with [].'
)


class LocalReader:
    def __init__(self, client) -> None:
        self.client = client

    def candidates(self, text: str) -> list[dict]:
        found = self._ask(CANDIDATES, text, "[", "]")
        if not isinstance(found, list) or not all(isinstance(f, dict) for f in found):
            return []
        return [{**f, "slot": " ".join(map(str, f["slot"]))} if isinstance(f.get("slot"), list) else f
                for f in found]

    def request(self, text: str) -> str | None:
        return self._request(REQUEST, text)

    def request_again(self, text: str) -> str | None:
        return self._request(REQUEST_AGAIN, text)

    def _request(self, system: str, text: str) -> str | None:
        found = self._ask(system, text, "{", "}")
        said = found.get("request") if isinstance(found, dict) else None
        return said if said in ("forget", "limit") else None

    def _ask(self, system: str, text: str, opening: str, closing: str):
        """The JSON in the reply, or None."""
        reply = self.client.chat([{"role": "user", "content": text}], system=system).text.strip()
        start, end = reply.find(opening), reply.rfind(closing)
        if start < 0 or end < start:
            return None
        try:
            return json.loads(reply[start:end + 1])
        except ValueError:
            return None

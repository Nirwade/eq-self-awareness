"""Local language model client (Ollama). Uses only the standard library.

Privacy rule (C-39): personal text must not leave this machine, so the client
refuses any host that is not local unless a caller explicitly allows it.
Calls use a fixed seed and temperature 0 by default so runs can be repeated.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urlparse

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}
DEFAULT_MODEL = "llama3.1:8b"
QUICK_MODEL = "llama3.2:3b"


class LlmError(Exception):
    """The local model could not be reached or returned something unusable."""


class RemoteHostRefused(LlmError):
    """The configured host is not this machine."""


@dataclass(frozen=True)
class LlmResult:
    text: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_ms: float
    tokens_per_second: float


class OllamaClient:
    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        host: str = "http://localhost:11434",
        temperature: float = 0.0,
        seed: int = 0,
        num_predict: int = 300,
        num_ctx: int = 8192,
        timeout: float = 180.0,
        log_path: Path | None = None,
        allow_remote: bool = False,
    ) -> None:
        name = urlparse(host).hostname or ""
        if name not in LOCAL_HOSTS and not allow_remote:
            raise RemoteHostRefused(f"Refusing non-local host {host!r}: personal data stays on this machine")
        self.model = model
        self.host = host.rstrip("/")
        self.temperature = temperature
        self.seed = seed
        self.num_predict = num_predict
        self.num_ctx = num_ctx  # Ollama silently cuts prompts past its default of 4096 tokens
        self.timeout = timeout
        self.log_path = log_path

    def is_available(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.host}/api/tags", timeout=3):
                return True
        except (urllib.error.URLError, OSError):
            return False

    def chat(self, messages: list[dict[str, str]], system: str | None = None) -> LlmResult:
        """Send a conversation and return the reply. `messages` are {"role", "content"}."""
        payload = {
            "model": self.model,
            "messages": ([{"role": "system", "content": system}] if system else []) + messages,
            "stream": False,
            "options": {
                "temperature": self.temperature,
                "seed": self.seed,
                "num_predict": self.num_predict,
                "num_ctx": self.num_ctx,
            },
        }
        request = urllib.request.Request(
            f"{self.host}/api/chat",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        started = time.perf_counter()
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read())
        except (urllib.error.URLError, OSError, json.JSONDecodeError) as error:
            raise LlmError(f"Local model call failed: {error}") from error
        total_ms = (time.perf_counter() - started) * 1000
        try:
            text = body["message"]["content"]
        except (KeyError, TypeError) as error:
            raise LlmError(f"Unexpected reply from the local model: {body!r:.200}") from error
        completion = int(body.get("eval_count", 0))
        eval_seconds = body.get("eval_duration", 0) / 1e9
        result = LlmResult(
            text=text,
            model=self.model,
            prompt_tokens=int(body.get("prompt_eval_count", 0)),
            completion_tokens=completion,
            total_ms=round(total_ms, 1),
            tokens_per_second=round(completion / eval_seconds, 1) if eval_seconds else 0.0,
        )
        self._log(payload, result)
        return result

    def _log(self, payload: dict, result: LlmResult) -> None:
        if self.log_path is None:
            return
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"request": payload, "result": asdict(result)}) + "\n")

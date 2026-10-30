"""Tests for the local Ollama client. A fake local server stands in for Ollama."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import ClassVar

import pytest

from eq_layer.llm import QUICK_MODEL, LlmError, OllamaClient, RemoteHostRefused


class _Handler(BaseHTTPRequestHandler):
    seen: ClassVar[list[dict]] = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _Handler.seen.append(body)
        reply = {
            "message": {"role": "assistant", "content": "blue"},
            "prompt_eval_count": 12,
            "eval_count": 5,
            "eval_duration": 250_000_000,
        }
        data = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args):
        pass


@pytest.fixture
def fake_server():
    _Handler.seen = []
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def test_chat_sends_fixed_settings_and_parses_reply(fake_server):
    client = OllamaClient(model="m", host=fake_server, seed=7, num_predict=50)
    result = client.chat([{"role": "user", "content": "colour?"}], system="be brief")
    sent = _Handler.seen[0]
    assert sent["model"] == "m"
    assert sent["stream"] is False
    assert sent["options"] == {"temperature": 0.0, "seed": 7, "num_predict": 50, "num_ctx": 8192}
    assert sent["messages"][0] == {"role": "system", "content": "be brief"}
    assert result.text == "blue"
    assert (result.prompt_tokens, result.completion_tokens) == (12, 5)
    assert result.tokens_per_second == 20.0


def test_call_log_is_written_only_when_asked(fake_server, tmp_path):
    OllamaClient(host=fake_server).chat([{"role": "user", "content": "hi"}])
    log = tmp_path / "calls.jsonl"
    OllamaClient(host=fake_server, log_path=log).chat([{"role": "user", "content": "hi"}])
    lines = log.read_text().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["result"]["text"] == "blue"


def test_non_local_host_is_refused():
    for host in ("http://example.com:11434", "https://api.somewhere.ai", "http://192.168.1.20:11434"):
        with pytest.raises(RemoteHostRefused):
            OllamaClient(host=host)


def test_remote_host_needs_an_explicit_override():
    assert OllamaClient(host="http://example.com", allow_remote=True).host == "http://example.com"


def test_unreachable_server_raises_a_clear_error():
    client = OllamaClient(host="http://127.0.0.1:9", timeout=1)
    assert client.is_available() is False
    with pytest.raises(LlmError):
        client.chat([{"role": "user", "content": "hi"}])


def test_real_local_model_answers_repeatably():
    client = OllamaClient(model=QUICK_MODEL, num_predict=20)
    if not client.is_available():
        pytest.skip("Ollama is not running")
    messages = [{"role": "user", "content": "Reply with exactly one word: the colour of the sky."}]
    first, second = client.chat(messages), client.chat(messages)
    assert first.text.strip()
    assert first.text == second.text  # fixed seed and temperature 0

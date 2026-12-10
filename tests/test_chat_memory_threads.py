"""The chat window serves every request on a new thread; memory must keep working across them."""

import json
import threading
import urllib.error
import urllib.request

import pytest

from eq_layer.llm import LlmResult
from eq_memory.embedding import HashEmbedder
from eq_ui.app import ChatApp
from eq_ui.server import serve


class FakeClient:
    def __init__(self):
        self.systems = []

    def chat(self, messages, system=None):
        self.systems.append(system)
        return LlmResult("ok", "fake", 7, 2, 5.0, 10.0)


@pytest.fixture
def window(tmp_path):
    client = FakeClient()
    app = ChatApp(tmp_path, embedder=HashEmbedder(), client_factory=lambda s: client)
    server = serve(app, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"

    def call(path, method="GET", body=None):
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(base + path, data, {"Content-Type": "application/json"}, method=method)
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read())

    call.client = client
    yield call
    server.shutdown()
    server.server_close()


def test_every_memory_request_works_not_only_the_first(window):
    assert window("/api/memories")["memories"] == []
    added = window("/api/memories", "POST", {"text": "My dog is called Luna."})
    assert [m["text"] for m in window("/api/memories")["memories"]] == ["My dog is called Luna."]
    window(f"/api/memories/{added['id']}", "PUT", {"text": "My dog is called Max."})
    assert [m["text"] for m in window("/api/memories")["memories"]] == ["My dog is called Max."]
    reply = window("/api/chat", "POST", {"text": "What is my dog called?", "settings": {"use_memory": True}})
    assert reply["reply"] == "ok" and [f["text"] for f in reply["facts"]] == ["My dog is called Max."]
    assert "My dog is called Max." in window.client.systems[-1]
    window(f"/api/memories/{added['id']}", "DELETE")
    assert window("/api/memories")["memories"] == []


def test_many_requests_at_the_same_time_all_succeed(window):
    errors = []

    def work(n):
        try:
            window("/api/memories", "POST", {"text": f"fact number {n}"})
            window("/api/memories")
            window("/api/chat", "POST", {"text": "tell me a fact", "settings": {"use_memory": True}})
        except Exception as error:  # noqa: BLE001
            errors.append(repr(error))

    threads = [threading.Thread(target=work, args=(n,)) for n in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert sorted(m["text"] for m in window("/api/memories")["memories"]) == sorted(f"fact number {n}" for n in range(12))


def test_a_memory_error_still_reaches_the_window_and_later_requests_work(window):
    with pytest.raises(urllib.error.HTTPError) as caught:
        window("/api/memories/missing", "DELETE")
    assert caught.value.code in (400, 500)
    assert window("/api/memories")["memories"] == []


def _on_new_thread(work):
    box = {}

    def run():
        try:
            box["result"] = work()
        except Exception as error:  # noqa: BLE001
            box["error"] = error

    thread = threading.Thread(target=run)
    thread.start()
    thread.join()
    if "error" in box:
        raise box["error"]
    return box["result"]


def test_a_store_opened_on_one_thread_is_usable_from_another(tmp_path):
    """Deterministic form of the bug: this thread stays alive, so the second one cannot share its identity."""
    client = FakeClient()
    app = ChatApp(tmp_path, embedder=HashEmbedder(), client_factory=lambda s: client)
    added = app.add_memory("My dog is called Luna.")
    assert [m["text"] for m in _on_new_thread(app.list_memories)] == ["My dog is called Luna."]
    _on_new_thread(lambda: app.update_memory(added["id"], "My dog is called Max."))
    reply = _on_new_thread(lambda: app.chat({"text": "dog name?", "settings": {"use_memory": True}}))
    assert [f["text"] for f in reply["facts"]] == ["My dog is called Max."]
    _on_new_thread(lambda: app.delete_memory(added["id"]))
    assert app.list_memories() == []

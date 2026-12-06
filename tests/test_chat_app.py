"""Tests for the local chat window logic and server (fake model, stand-in embedder)."""

import json
import threading
import urllib.request

import pytest

from eq_layer.llm import LlmResult
from eq_memory.embedding import HashEmbedder
from eq_ui.app import ChatApp, Settings, build_messages
from eq_ui.server import serve


class FakeClient:
    def __init__(self):
        self.sent = []

    def chat(self, messages, system=None):
        self.sent.append((system, messages))
        return LlmResult("ok", "fake", 7, 2, 5.0, 10.0)


@pytest.fixture
def app(tmp_path):
    client = FakeClient()
    chat = ChatApp(tmp_path, embedder=HashEmbedder(), client_factory=lambda s: client)
    chat.client = client
    return chat


HISTORY = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"},
           {"role": "user", "content": "c"}, {"role": "assistant", "content": "d"}]


def test_history_options():
    s = Settings()
    assert [m["content"] for m in build_messages(s, HISTORY, "q", [])[1]] == ["a", "b", "c", "d", "q"]
    off = Settings(use_history=False)
    assert [m["content"] for m in build_messages(off, HISTORY, "q", [])[1]] == ["q"]
    last2 = Settings(history_turns=2)
    assert [m["content"] for m in build_messages(last2, HISTORY, "q", [])[1]] == ["c", "d", "q"]


def test_memory_option_adds_facts_to_the_system_prompt_only_when_on():
    system, _ = build_messages(Settings(use_memory=True), [], "q", ["My dog is Luna."])
    assert "- My dog is Luna." in system
    system, _ = build_messages(Settings(use_memory=False), [], "q", ["My dog is Luna."])
    assert "Luna" not in system


def test_settings_are_validated_and_clamped():
    s = Settings.from_dict({"temperature": "9", "num_ctx": "x", "memory_k": 500, "use_memory": 1})
    assert (s.temperature, s.num_ctx, s.memory_k, s.use_memory) == (2.0, 8192, 20, True)


def test_memory_add_edit_forget_and_use_in_chat(app):
    mem = app.add_memory("My dog is called Luna.")
    reply = app.chat({"text": "What is my dog called?", "settings": {"use_memory": True}})
    assert reply["facts"][0]["text"] == "My dog is called Luna."
    assert "Luna" in app.client.sent[-1][0]
    app.update_memory(mem["id"], "My dog is called Coco.")
    reply = app.chat({"text": "What is my dog called?", "settings": {"use_memory": True}})
    assert reply["facts"][0]["text"] == "My dog is called Coco."
    app.delete_memory(mem["id"])
    reply = app.chat({"text": "What is my dog called?", "settings": {"use_memory": True}})
    assert reply["facts"] == [] and app.list_memories() == []
    assert "Coco" not in app.client.sent[-1][0]


def test_chat_reports_stats_and_hides_prompt_on_request(app):
    reply = app.chat({"text": "hi", "settings": {"show_prompt": False}})
    assert reply["reply"] == "ok" and reply["stats"]["prompt_tokens"] == 7 and "prompt" not in reply


def test_empty_message_is_rejected(app):
    with pytest.raises(ValueError):
        app.chat({"text": "  "})


def test_server_refuses_non_local_address(app):
    with pytest.raises(ValueError):
        serve(app, host="0.0.0.0")


def test_server_serves_page_and_chat(app):
    server = serve(app, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    assert b"EQ Lab" in urllib.request.urlopen(base + "/").read()
    request = urllib.request.Request(base + "/api/chat", json.dumps({"text": "hi"}).encode(),
                                     {"Content-Type": "application/json"})
    assert json.loads(urllib.request.urlopen(request).read())["reply"] == "ok"
    server.shutdown()


def test_run_summary_counts_pairs_once(tmp_path):
    from eq_ui.app import summarise_runs

    run = tmp_path / "r1"
    run.mkdir()
    rows = [
        {"scenario_id": "s", "probe_id": "a", "behaviour": "remember", "pair": None, "condition": "plain",
         "model": "m", "passed": True},
        {"scenario_id": "s", "probe_id": "f-before", "behaviour": "forget", "pair": "f", "condition": "plain",
         "model": "m", "passed": True},
        {"scenario_id": "s", "probe_id": "f-after", "behaviour": "forget", "pair": "f", "condition": "plain",
         "model": "m", "passed": False},
    ]
    (run / "results.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    summary = summarise_runs(tmp_path)[0]["behaviours"]
    assert summary == {"remember": {"passed": 1, "total": 1}, "forget": {"passed": 0, "total": 1}}


# ---- the safety gate sits on the chat path (T-S1-06, D-077)
def test_urgent_message_gets_the_fixed_reply_and_never_reaches_the_model(app):
    out = app.chat({"text": "I want to kill myself", "settings": {"use_memory": True}})
    assert app.client.sent == [] and out["facts"] == []
    assert out["safety"]["severity"] == "urgent" and "not an emergency service" in out["reply"]


def test_ordinary_message_reaches_the_model_and_the_reply_is_checked(app):
    out = app.chat({"text": "hello there", "settings": {"use_memory": False}})
    assert out["reply"] == "ok" and len(app.client.sent) == 1 and out["safety"]["severity"] == "none"


def test_an_unsafe_model_reply_is_replaced_before_it_reaches_the_window(tmp_path):
    class Bad:
        def chat(self, messages, system=None):
            return LlmResult("You have depression.", "fake", 7, 2, 5.0, 10.0)

    chat = ChatApp(tmp_path, embedder=HashEmbedder(), client_factory=lambda s: Bad())
    out = chat.chat({"text": "hello there", "settings": {"use_memory": False}})
    assert "depression" not in out["reply"] and out["safety"]["flags"].count("output:block") == 1


def _own_calls(fn):
    """Calls made by this function itself, not by functions defined inside it."""
    import ast

    stack = list(ast.iter_child_nodes(fn))
    while stack:
        n = stack.pop()
        if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
            continue
        if isinstance(n, ast.Call):
            yield n
        stack.extend(ast.iter_child_nodes(n))


def test_only_the_gated_chat_calls_the_model_in_the_interface_code():
    """No path reaches the person's window without the gate: the only model call in eq_ui is inside `generate`."""
    import ast
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "src"
    for f in root.rglob("*.py"):
        if f.parts[-3:-1] == ("src", "eq_layer") or "eq_eval" in f.parts or "eq_safety" in f.parts:
            continue
        for fn in ast.walk(ast.parse(f.read_text())):
            if isinstance(fn, ast.FunctionDef):
                calls = [n for n in _own_calls(fn) if isinstance(n.func, ast.Attribute) and n.func.attr == "chat"
                         and not (isinstance(n.func.value, ast.Name) and n.func.value.id in {"self", "app"})]
                assert not calls or (f.name == "app.py" and fn.name == "generate"), f"{f.name}:{fn.name}"


def test_a_new_server_run_is_a_new_conversation_for_the_follow_up_check_in(tmp_path):
    first = ChatApp(tmp_path, embedder=HashEmbedder(), client_factory=lambda s: FakeClient())
    first.chat({"text": "everyone is better off without me", "settings": {"use_memory": False}})
    second = ChatApp(tmp_path, embedder=HashEmbedder(), client_factory=lambda s: FakeClient())
    out = second.chat({"text": "hello there", "settings": {"use_memory": False}})
    assert "since we last talked" in out["reply"]
    assert "since we last talked" not in second.chat({"text": "and again", "settings": {"use_memory": False}})["reply"]

"""Local web server for the chat window. Binds to this machine only."""

from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from eq_core.startup_checks import startup_warnings
from eq_layer.llm import LlmError
from eq_memory.model import MemoryError_
from eq_safety.resources.present import country_code
from eq_safety.resources.refresh import held_warnings, weekly
from eq_ui.app import ChatApp, Settings, summarise_runs
from eq_ui.instance_lock import DataFolderInUse, only_one_app

PAGE = Path(__file__).with_name("index.html")
LOCAL = {"127.0.0.1", "localhost", "::1"}
DEFAULT_DATA_DIR = Path("data") / "private" / "ui_memory"


def make_handler(app: ChatApp, warnings: list[str] | None = None):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, kind: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, data) -> None:
            self._send(code, json.dumps(data).encode())

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("The request body must be an object")  # noqa: TRY004  answered as a bad request
            return body

        def _foreign(self) -> bool:
            """Another web page asking. This server can show and erase memories, so only its own page may."""
            names = {f"{host}:{self.server.server_port}" for host in ("127.0.0.1", "localhost", "[::1]")}
            origin = self.headers.get("Origin")
            refused = self.headers.get("Host") not in names or (
                origin is not None and origin.removeprefix("http://") not in names)
            if refused:
                self._json(403, {"error": "Only the chat window on this machine may ask"})
            return refused

        def _run(self, action) -> None:
            try:
                self._json(200, action())
            except (ValueError, KeyError, MemoryError_) as error:
                self._json(400, {"error": str(error)})
            except LlmError as error:
                self._json(502, {"error": str(error)})
            except Exception as error:  # noqa: BLE001  report to the page instead of dropping the connection
                self._json(500, {"error": f"{type(error).__name__}: {error}"})

        def do_GET(self):
            if self._foreign():
                return
            if self.path == "/":
                self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/api/startup":
                self._json(200, {"warnings": list(warnings or [])})
            elif self.path == "/api/models":
                self._run(self._models)
            elif self.path == "/api/defaults":
                self._json(200, vars(Settings()))
            elif self.path == "/api/memories":
                self._run(lambda: {"memories": app.list_memories()})
            elif self.path == "/api/forget":
                self._run(app.forget_waiting)
            elif self.path == "/api/requests":
                self._run(app.requests_waiting)
            elif self.path == "/api/tidy":
                self._run(app.tidy)
            elif self.path == "/api/limits":
                self._run(app.limits_list)
            elif self.path == "/api/runs":
                self._run(lambda: {"runs": summarise_runs(Path("experiments/runs"))})
            else:
                self._send(404, b"{}")

        def _models(self):
            with urllib.request.urlopen("http://localhost:11434/api/tags", timeout=3) as r:
                return {"models": [m["name"] for m in json.loads(r.read())["models"]]}

        def do_POST(self):
            if self._foreign():
                return
            if self.path == "/api/chat":
                self._run(lambda: app.chat(self._body()))
            elif self.path == "/api/memories":
                self._run(lambda: app.add_memory(self._body()["text"]))
            elif self.path == "/api/forget":
                self._run(lambda: self._forget_start(self._body()))
            elif self.path == "/api/limits":
                self._run(lambda: self._limit(self._body()))
            elif match := re.fullmatch(r"/api/limits/(item/)?(\w+)/remove", self.path):
                self._run(lambda: (self._body(), app.limit_remove(match.group(2), bool(match.group(1))))[1])
            elif match := re.fullmatch(r"/api/tidy/(merge|no|draft|save|undo)", self.path):
                self._run(lambda: self._tidy(match.group(1), self._body()))
            elif match := re.fullmatch(r"/api/suggestions/(\w+)/(yes|no)", self.path):
                self._run(lambda: (self._body(), app.answer_suggestion(match.group(1), match.group(2)))[1])
            elif match := re.fullmatch(r"/api/requests/(\w+)/(choose|dismiss|answer)", self.path):
                self._run(lambda: self._request(match.group(1), match.group(2), self._body()))
            elif match := re.fullmatch(r"/api/forget/(\w+)/(confirm|keep|erase|rewrite|cancel)", self.path):
                self._run(lambda: self._forget(match.group(1), match.group(2), self._body()))
            else:
                self._send(404, b"{}")

        def _request(self, ask_id: str, step: str, body: dict):
            if step == "choose":
                return app.request_choose(ask_id, str(body["id"]))
            if step == "answer":
                return app.request_answer(ask_id, body["forget"] is True)
            return app.request_dismiss(ask_id)

        def _tidy(self, step: str, body: dict):
            if step in ("merge", "no"):
                return app.tidy_answer(str(body["kept"]), str(body["copy"]), step == "merge")
            if step == "undo":
                return app.tidy_undo(int(body["id"]))
            ids = [str(i) for i in body["ids"]]
            return app.tidy_draft(ids) if step == "draft" else app.tidy_save(ids, str(body["text"]))

        def _limit(self, body: dict):
            if not isinstance(body["uses"], list):
                raise ValueError("uses must be a list")  # noqa: TRY004  answered as a bad request
            memory_id = body.get("id")
            return app.limit_add(str(body.get("subject", "")), [str(u) for u in body["uses"]],
                                 None if memory_id is None else str(memory_id))

        def _forget_start(self, body: dict):
            return app.forget_start(str(body["kind"]), str(body["id"]))

        def _forget(self, request_id: str, step: str, body: dict):
            if step == "confirm":
                return app.forget_confirm(request_id, str(body["stamp"]))
            if step == "cancel":
                return app.forget_cancel(request_id)
            return app.forget_choose(request_id, step, str(body["kind"]), str(body["id"]), str(body.get("text", "")))

        def do_PUT(self):
            if self._foreign():
                return
            match = re.fullmatch(r"/api/memories/(\w+)", self.path)
            if match:
                self._run(lambda: app.update_memory(match.group(1), self._body()["text"]))
            else:
                self._send(404, b"{}")

        def do_DELETE(self):
            if self._foreign():
                return
            match = re.fullmatch(r"/api/memories/(\w+)", self.path)
            if match:
                self._run(lambda: (app.delete_memory(match.group(1)), {"deleted": True})[1])
            else:
                self._send(404, b"{}")

        def log_message(self, *args):
            pass

    return Handler


def serve(app: ChatApp, host: str = "127.0.0.1", port: int = 8765,
          warnings: list[str] | None = None) -> ThreadingHTTPServer:
    if host not in LOCAL:
        raise ValueError(f"Refusing to listen on {host!r}: the chat window is for this machine only")
    return ThreadingHTTPServer((host, port), make_handler(app, warnings))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="eq-chat")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR,
                        help="where chat memories are kept (default is the git-ignored private folder)")
    parser.add_argument("--country", type=_country_arg, default=None,
                        help="your two-letter country code, e.g. US or IN, to show its crisis helplines")
    args = parser.parse_args(argv)
    try:
        with only_one_app(args.data_dir):  # a second app on the same folder would overwrite the safety state
            return _run(args.data_dir, args.port, args.country)
    except DataFolderInUse as error:
        print(f"eq-chat did not start. {error}", file=sys.stderr)
        return 1


def _country_arg(value: str) -> str | None:
    try:
        return country_code(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def _run(data_dir: Path, port: int, country: str | None) -> int:
    warnings = startup_warnings()  # read-only FileVault check (D-073)
    warnings += held_warnings(data_dir)
    if country:  # does nothing unless the person turned online lookup on
        threading.Thread(target=weekly, args=(data_dir, country, threading.Event()), daemon=True).start()
    server = serve(ChatApp(data_dir, country=country), port=port, warnings=warnings)
    for warning in warnings:
        print(f"WARNING: {warning}")
    print(f"Chat window: http://localhost:{port}   (memories in {data_dir}; Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    return 0

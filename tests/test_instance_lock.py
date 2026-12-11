"""A second chat app must refuse to start on a data folder that is already in use."""

import subprocess
import sys

import pytest

from eq_ui import server
from eq_ui.instance_lock import LOCK_NAME, DataFolderInUse, only_one_app

HOLD = """
import sys, time
from eq_ui.instance_lock import only_one_app
with only_one_app(sys.argv[1]):
    print("held", flush=True)
    time.sleep(60)
"""


@pytest.fixture
def other_process(tmp_path):
    """A real second process that holds the data folder."""
    process = subprocess.Popen([sys.executable, "-c", HOLD, str(tmp_path)], stdout=subprocess.PIPE, text=True)
    assert process.stdout.readline().strip() == "held"
    yield process
    process.kill()
    process.wait(timeout=10)


def test_a_second_app_is_refused_while_another_process_holds_the_folder(other_process, tmp_path):
    with pytest.raises(DataFolderInUse, match="already using"), only_one_app(tmp_path):
        pass


def test_eq_chat_does_not_start_and_says_why(other_process, tmp_path, monkeypatch, capsys):
    def never(*args, **kwargs):
        raise AssertionError("a refused app must not open the data or listen on a port")

    monkeypatch.setattr(server, "ChatApp", never)
    monkeypatch.setattr(server, "serve", never)
    assert server.main(["--data-dir", str(tmp_path), "--port", "0"]) == 1
    message = capsys.readouterr().err
    assert "did not start" in message and str(tmp_path) in message and "--data-dir" in message


def test_the_folder_is_free_again_even_if_the_first_app_is_killed(other_process, tmp_path):
    other_process.kill()  # no chance to clean up, like a crash
    other_process.wait(timeout=10)
    with only_one_app(tmp_path):
        assert (tmp_path / LOCK_NAME).exists()


def test_a_different_folder_is_not_blocked(other_process, tmp_path):
    with only_one_app(tmp_path / "another"):
        pass


def test_another_path_to_the_same_folder_is_still_refused(other_process, tmp_path, tmp_path_factory):
    link = tmp_path_factory.mktemp("links") / "same"
    link.symlink_to(tmp_path)
    with pytest.raises(DataFolderInUse), only_one_app(link):
        pass


def test_the_lock_is_released_after_a_normal_stop_and_after_an_error(tmp_path):
    with only_one_app(tmp_path):
        pass
    with pytest.raises(ZeroDivisionError), only_one_app(tmp_path):
        raise ZeroDivisionError
    with only_one_app(tmp_path):
        pass


def test_a_missing_folder_is_created_and_the_lock_file_is_private_and_empty(tmp_path):
    folder = tmp_path / "new" / "data"
    with only_one_app(folder):
        lock = folder / LOCK_NAME
        assert lock.stat().st_mode & 0o077 == 0 and lock.read_bytes() == b""


def test_eq_chat_holds_the_folder_while_it_runs(tmp_path, monkeypatch):
    seen = []

    class Server:
        def serve_forever(self):
            try:
                with only_one_app(tmp_path):
                    seen.append("free")
            except DataFolderInUse:
                seen.append("held")
            raise KeyboardInterrupt

    monkeypatch.setattr(server, "startup_warnings", list)
    monkeypatch.setattr(server, "ChatApp", lambda data_dir, country=None: object())
    monkeypatch.setattr(server, "serve", lambda app, port, warnings: Server())
    assert server.main(["--data-dir", str(tmp_path)]) == 0
    assert seen == ["held"]

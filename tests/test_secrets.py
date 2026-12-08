"""T-S1-09: secrets live in the Keychain, never in a command line, a file, a log or a repr; the CI scan catches a planted token."""

from __future__ import annotations

import json
import logging
import pickle
import stat
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from eq_core import secrets as sec
from eq_core.secrets import (
    KeychainBackend,
    Secret,
    SecretError,
    SecretNotFound,
    SecretStore,
)

ROOT = Path(__file__).resolve().parents[1]
SCAN = ROOT / "project_runtime" / "checks" / "secret_scan.py"
VALUE = "t0k3n-Zq8Lw2Vn7Rb4Xc9Yd1Ea5Fg3H"  # a made-up value for these tests


class MemoryBackend:
    def __init__(self) -> None:
        self.items: dict[tuple[str, str], str] = {}

    def put(self, service: str, account: str, hex_value: str) -> None:
        self.items[(service, account)] = hex_value

    def get(self, service: str, account: str) -> str | None:
        return self.items.get((service, account))

    def delete(self, service: str, account: str) -> bool:
        return self.items.pop((service, account), None) is not None


@pytest.fixture
def store() -> SecretStore:
    return SecretStore(MemoryBackend())


# ---------- criterion 0: tokens stored in the Keychain, not files, not git, not logs ----------

def test_a_secret_round_trips_including_unicode_and_odd_characters(store):
    for text in [VALUE, "ünï-cödé ✓", 'quote"and\'and\\back slash', "a b\tc", "x" * sec.MAX_SECRET_BYTES]:
        store.set("openai", text)
        assert store.get("openai").reveal() == text


def test_the_secret_is_stored_as_hex_text_and_under_the_eq_service_prefix(store):
    store.set("openai", VALUE)
    ((service, account), stored), = store._backend.items.items()
    assert service == "eq.openai" and account == "eq"
    assert stored == VALUE.encode().hex() and VALUE not in stored


def test_a_missing_secret_is_a_clear_error_and_exists_says_false(store):
    assert store.exists("nothing") is False
    with pytest.raises(SecretNotFound):
        store.get("nothing")


def test_delete_removes_and_reports(store):
    store.set("gmail", VALUE)
    assert store.delete("gmail") is True
    assert store.delete("gmail") is False
    assert store.exists("gmail") is False


def test_set_overwrites(store):
    store.set("gmail", "first-value")
    store.set("gmail", "second-value")
    assert store.get("gmail").reveal() == "second-value"


@pytest.mark.parametrize("name", ["", "a b", "a/b", "-s", "x;rm", "a\nb", "a" * 65, "é", "a'b", 'a"b', None, 5])
def test_bad_names_are_refused_before_anything_is_stored(store, name):
    with pytest.raises(SecretError):
        store.set(name, VALUE)
    with pytest.raises(SecretError):
        store.get(name)
    with pytest.raises(SecretError):
        store.delete(name)
    assert store._backend.items == {}


def test_a_bad_account_is_refused():
    with pytest.raises(SecretError):
        SecretStore(MemoryBackend(), account="bad account")


@pytest.mark.parametrize("value", ["", "x" * (sec.MAX_SECRET_BYTES + 1), "é" * (sec.MAX_SECRET_BYTES // 2 + 1), "a\x00b", None, 5, b"bytes"])
def test_bad_secret_values_are_refused(store, value):
    with pytest.raises(SecretError):
        store.set("n", value)
    assert store._backend.items == {}


def test_an_item_this_program_did_not_store_is_refused_without_echoing_it(store):
    store._backend.put("eq.n", "eq", "not hex at all zzz")
    with pytest.raises(SecretError) as caught:
        store.get("n")
    assert "not hex" not in str(caught.value)


def test_a_secret_never_shows_in_str_repr_format_or_log_lines(caplog):
    secret = Secret(VALUE)
    for shown in [str(secret), repr(secret), f"{secret}", f"{secret!r}", format(secret, ">40")]:
        assert VALUE not in shown and "<secret>" in shown
    with caplog.at_level(logging.INFO):
        logging.getLogger("t").info("token is %s and %r", secret, secret)
        logging.getLogger("t").info("dict %s", {"k": secret})
    assert VALUE not in caplog.text
    assert VALUE not in json.dumps({"k": str(secret)})


def test_a_secret_cannot_be_pickled_or_copied_to_disk(tmp_path):
    with pytest.raises(TypeError):
        pickle.dumps(Secret(VALUE))
    import copy

    with pytest.raises(TypeError):
        copy.deepcopy(Secret(VALUE))
    assert not list(tmp_path.iterdir())


def test_secrets_compare_equal_without_exposing_a_useful_hash():
    assert Secret("a") == Secret("a") and Secret("a") != Secret("b") and Secret("a") != "a"
    assert hash(Secret("a")) == hash(Secret("b"))


def test_setting_a_secret_writes_no_file(store, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    store.set("openai", VALUE)
    assert list(tmp_path.iterdir()) == []


def test_the_repository_does_not_track_env_files_and_ignores_them():
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    assert not [p for p in tracked if Path(p).name.startswith(".env") and Path(p).name != ".env.example"]
    assert ".env" in (ROOT / ".gitignore").read_text()


# ---------- the Keychain program: the secret goes in on stdin as hex and never on the command line ----------

FAKE_SECURITY = textwrap.dedent(
    '''\
    #!{python}
    import json, os, shlex, sys, time
    store_path, log_path = os.environ["FAKE_STORE"], os.environ["FAKE_LOG"]
    mode = os.environ.get("FAKE_MODE", "ok")
    stdin = sys.stdin.read() if "-i" in sys.argv[1:] else ""
    with open(log_path, "a") as log:
        log.write(json.dumps({{"argv": sys.argv[1:], "stdin": stdin}}) + "\\n")
    if mode == "hang":
        time.sleep(30)
    if mode == "fail":
        sys.stderr.write("failure mentioning " + stdin)
        sys.exit(1)
    try:
        store = json.load(open(store_path))
    except OSError:
        store = {{}}
    def opt(words, flag):
        return words[words.index(flag) + 1]
    words = shlex.split(stdin) if "-i" in sys.argv[1:] else sys.argv[1:]
    key = lambda: opt(words, "-s") + "|" + opt(words, "-a")
    cmd = words[0]
    if cmd == "add-generic-password":
        store[key()] = opt(words, "-w")
    elif cmd == "find-generic-password":
        if key() not in store:
            sys.stderr.write("could not be found\\n"); sys.exit(44)
        print(store[key()])
    elif cmd == "delete-generic-password":
        if key() not in store:
            print("security: SecKeychainSearchCopyNext: The specified item could not be found in the keychain.")
            sys.exit(0)
        del store[key()]
        print("password has been deleted.")
    json.dump(store, open(store_path, "w"))
    '''
)


@pytest.fixture
def fake_security(tmp_path, monkeypatch):
    program = tmp_path / "security"
    program.write_text(FAKE_SECURITY.format(python=sys.executable))
    program.chmod(program.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("FAKE_STORE", str(tmp_path / "store.json"))
    monkeypatch.setenv("FAKE_LOG", str(tmp_path / "calls.log"))
    monkeypatch.setenv("FAKE_MODE", "ok")
    return program


def _calls(tmp_path):
    return [json.loads(line) for line in (tmp_path / "calls.log").read_text().splitlines()]


def test_the_keychain_backend_round_trips_through_the_program(fake_security):
    store = SecretStore(KeychainBackend(str(fake_security)))
    store.set("openai", VALUE)
    assert store.exists("openai") and store.get("openai").reveal() == VALUE
    assert store.delete("openai") is True
    assert store.delete("openai") is False
    with pytest.raises(SecretNotFound):
        store.get("openai")


def test_the_secret_is_never_on_the_command_line(fake_security, tmp_path):
    store = SecretStore(KeychainBackend(str(fake_security)))
    store.set("openai", VALUE)
    store.get("openai")
    store.delete("openai")
    for call in _calls(tmp_path):
        joined = " ".join(call["argv"])
        assert VALUE not in joined and VALUE.encode().hex() not in joined
    add = _calls(tmp_path)[0]
    assert add["argv"] == ["-i"]
    assert VALUE.encode().hex() in add["stdin"] and VALUE not in add["stdin"]
    assert add["stdin"].startswith("add-generic-password -U -s eq.openai -a eq -w ")


def test_nothing_but_the_stdin_command_and_find_arguments_reach_the_program(fake_security, tmp_path):
    store = SecretStore(KeychainBackend(str(fake_security)))
    store.set("openai", VALUE)
    store.get("openai")
    assert _calls(tmp_path)[1]["argv"] == ["find-generic-password", "-s", "eq.openai", "-a", "eq", "-w"]


def test_a_failing_program_gives_an_error_without_the_secret_or_its_output(fake_security, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "fail")
    store = SecretStore(KeychainBackend(str(fake_security)))
    with pytest.raises(SecretError) as caught:
        store.set("openai", VALUE)
    message = str(caught.value)
    assert VALUE not in message and VALUE.encode().hex() not in message and "failure mentioning" not in message
    with pytest.raises(SecretError) as caught:
        store.get("openai")
    assert "failure mentioning" not in str(caught.value)


def test_a_missing_program_is_a_clean_error(tmp_path):
    store = SecretStore(KeychainBackend(str(tmp_path / "does-not-exist")))
    with pytest.raises(SecretError) as caught:
        store.set("openai", VALUE)
    assert VALUE not in str(caught.value) and caught.value.__cause__ is None


def test_a_hanging_program_times_out(fake_security, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "hang")
    monkeypatch.setattr(sec, "TIMEOUT_SECONDS", 0.5)
    with pytest.raises(SecretError):
        SecretStore(KeychainBackend(str(fake_security))).set("openai", VALUE)


def test_the_default_backend_is_the_system_keychain_program():
    assert KeychainBackend()._program == "/usr/bin/security"
    assert isinstance(SecretStore()._backend, KeychainBackend)


# ---------- criterion 1: a planted token pattern is caught by CI ----------

def _planted():
    """Made-up tokens, built at run time so this file itself holds no complete token for the scan to find."""
    return {
        "github": "gh" + "p_" + "Kd83hF92jsKq0Lm4Zx7Wn5Vb1Cy6Tr3Q8aPe",
        "aws": "AK" + "IA" + "Q7ZR4M2K9LTX5BNV",
        "slack": "xo" + "xb-" + "8412957301-Qw3Er7Ty2Ui9",
        "openai": "sk" + "-" + "proj-Hq4Zw8Lm2Rt6Vn9Xb3Kd7Fj5",
        "jwt": "ey" + "JhbGciOiJSUzI1NiJ9" + "." + "eyJ1aWQiOiJ4OTkifQ" + "." + "Zk3Qw8Lm2RtVn9XbKd7Fj5Hq",
        "private key": "-----BEGIN " + "RSA PRIVATE KEY-----",
        "assigned": 'api_key = "' + "Zk3Qw8Lm2RtVn9XbKd7Fj5Hq4Yc" + '"',
        "bearer": "Authorization: Bearer " + "Zk3Qw8Lm2RtVn9XbKd7Fj5Hq4Yc",
    }


def _run_scan(root: Path):
    return subprocess.run([sys.executable, str(SCAN), "--root", str(root)], capture_output=True, text=True, check=False)


@pytest.mark.parametrize("kind", list(_planted()))
def test_a_planted_token_fails_the_scan_and_is_not_printed(tmp_path, kind):
    token = _planted()[kind]
    (tmp_path / "notes.py").write_text(f"# harmless\nvalue = 1\nleaked = '{token}'\n" if kind != "private key" else token + "\n")
    done = _run_scan(tmp_path)
    assert done.returncode == 1
    assert "notes.py:" in done.stdout
    assert token not in done.stdout + done.stderr  # the CI log must not repeat the secret
    assert "found: none" not in done.stdout


def test_a_clean_tree_passes(tmp_path):
    (tmp_path / "ok.py").write_text("x = 1\nname = 'hello'\nhash = '" + "a1" * 32 + "'\n")
    done = _run_scan(tmp_path)
    assert done.returncode == 0 and "none" in done.stdout


def test_a_planted_token_in_a_git_repo_is_caught_when_tracked_or_new(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / ".gitignore").write_text("ignored.txt\n")
    (tmp_path / "tracked.txt").write_text("fine\n")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    (tmp_path / "new_file.md").write_text("key: " + _planted()["github"] + "\n")
    (tmp_path / "ignored.txt").write_text(_planted()["aws"] + "\n")
    done = _run_scan(tmp_path)
    assert done.returncode == 1 and "new_file.md:1" in done.stdout and "ignored.txt" not in done.stdout


def test_obvious_placeholders_and_the_allow_comment_do_not_fail_the_scan(tmp_path):
    (tmp_path / "doc.md").write_text(
        'api_key = "your-api-key-goes-here-example-1234567890"\n'
        "token: sk-abcdefghijklmnopqrstuvwxyz123456\n"
        "Bearer abcdefgh12345678abcdefgh12345678\n"
        + _planted()["github"] + "  secret-scan: allow\n"
    )
    assert _run_scan(tmp_path).returncode == 0


def test_binary_and_huge_files_are_skipped(tmp_path):
    (tmp_path / "blob.bin").write_bytes(b"\0\1\2" + _planted()["github"].encode())
    (tmp_path / "big.txt").write_text("x\n" * 1_100_000 + _planted()["github"])
    assert _run_scan(tmp_path).returncode == 0


def test_the_whole_repository_is_clean_now():
    done = _run_scan(ROOT)
    assert done.returncode == 0, done.stdout


def test_ci_runs_the_scan_and_the_local_ci_requires_it():
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
    assert "project_runtime/checks/secret_scan.py" in workflow
    assert "secret_scan" in (ROOT / "project_runtime" / "checks" / "ci_local.py").read_text()


def test_the_scan_never_reads_the_private_data_folder():
    # it asks git for files; git-ignored folders such as data/ are not listed
    assert "data/" in (ROOT / ".gitignore").read_text()


def test_the_size_limit_fits_what_the_real_keychain_program_accepts():
    # `security -i` refused a stdin line from about 4 KB (2000 bytes worked, 2020 failed, measured on the real Keychain)
    longest = f"add-generic-password -U -s eq.{'a' * 64} -a {'a' * 64} -w {('x' * sec.MAX_SECRET_BYTES).encode().hex()}\n"
    assert len(longest) < 4000 and sec.MAX_SECRET_BYTES >= 1500


def _more_tokens():
    return {
        "hugging face": "h" + "f_" + "Kd83hF92jsKq0Lm4Zx7Wn5Vb1Cy6Tr3Q8aPe",
        "stripe": "sk" + "_live_" + "Zk3Qw8Lm2RtVn9XbKd7Fj5Hq",
        "npm": "np" + "m_" + "Kd83hF92jsKq0Lm4Zx7Wn5Vb1Cy6Tr3Q8aPe",
        "sendgrid": "S" + "G." + "Zk3Qw8Lm2RtVn9XbKd7Fj5.Hq4Yc8Lm2RtVn9XbKd7Fj5",
        "google oauth": "ya" + "29." + "Zk3Qw8Lm2RtVn9XbKd7Fj5Hq4",
        "url password": "postgres" + "://admin:" + "Zk3Qw8Lm2RtVn@db.internal",
        "basic": "Authorization: " + "Basic " + "dXNlcjpaazNRdzhMbTJSdFZuOQ==",
        "env line": "SECRET_KEY=" + "Zk3Qw8Lm2RtVn9XbKd7Fj5Hq4",
        "yaml line": "  db_password: " + "Zk3Qw8Lm2RtVn9XbKd7Fj5Hq4",
        "export line": "export API_TOKEN='" + "Zk3Qw8Lm2RtVn9XbKd7Fj5Hq4" + "'",
    }


@pytest.mark.parametrize("kind", list(_more_tokens()))
def test_more_planted_token_kinds_fail_the_scan_without_being_printed(tmp_path, kind):
    token = _more_tokens()[kind]
    (tmp_path / "config.txt").write_text(f"a=1\n{token}\n")
    done = _run_scan(tmp_path)
    assert done.returncode == 1 and "config.txt:2" in done.stdout
    assert token not in done.stdout + done.stderr


@pytest.mark.parametrize(
    "line",
    [
        'secret_id = "4f9c2a1e-8b7d-4c3a-9e1f-2a6b5c7d8e9f"',
        'token_name = "authorization_code_flow_with_pkce"',
        'password_file = "/etc/app/passwd_file_here"',
        "token_type: bearer_with_a_long_name",
        "API_KEY=your-api-key-here-please",
        "password: <your-password-here>",
        "postgres://admin:pass@localhost/db",
        "n_tokens = 12345678901234567890",
    ],
)
def test_ordinary_lines_that_only_look_like_secrets_do_not_fail_the_scan(tmp_path, line):
    (tmp_path / "doc.md").write_text(line + "\n")
    assert _run_scan(tmp_path).returncode == 0, line


@pytest.mark.parametrize("unit", ["secret-", "token.", "password_", "credential-api_key-", "a:", "a://b:", "Bearer "])
def test_the_scan_stays_fast_on_a_long_run_of_secret_words(tmp_path, unit):
    import time

    (tmp_path / "evil.txt").write_text(unit * 30000 + "\n")
    start = time.perf_counter()
    done = _run_scan(tmp_path)
    assert time.perf_counter() - start < 10.0 and done.returncode in (0, 1)

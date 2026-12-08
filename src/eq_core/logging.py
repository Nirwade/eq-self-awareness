"""Log policy (T-S1-08, file 10 section 5). Logs may hold ids, hashes, counts, severities, timings, model names and digests,
error classes, token counts, verdicts and module names. They never hold message text, memory text, names, emails, phone
numbers, addresses, private file paths, tokens or query text.

Two layers:
1. `log_event` is the intended way to log: typed fields only. A field whose name is not on the allowed list is dropped
   (`<blocked>`). Each allowed field must also have the *shape* of its kind: counts and timings are numbers; hashes are hex;
   ids are short and contain a digit; categories are short lower-case words. Anything else becomes `<redacted>`.
2. `install_redaction` is the safety net for any other logging call in the process: it scrubs every log record (message,
   arguments and `extra` attributes) for emails, phone numbers, secret-looking tokens, credentials in Authorization headers
   and private file paths, and replaces an attached exception by its class name only. It never raises.
Limits (also in docs/design/16_EGRESS_AND_LOGS.md): a lower-case word in a category field (`reason=dana`) has the right shape,
so call sites must pass constants, never text that came from a person. Layer 2 cannot recognise free text it has no pattern
for, does not see `logging.makeLogRecord` (which bypasses the record factory), and only scrubs string `extra` values.
"""

from __future__ import annotations

import hashlib
import logging
import re
import unicodedata
from typing import Any
from urllib.parse import unquote

BLOCKED = "<blocked>"
REDACTED = "<redacted>"

_NUMERIC_NAMES = frozenset({"count", "turn", "step"})
_NUMERIC_SUFFIXES = ("_count", "_ms", "_s", "_tokens")
_HASH_NAMES = frozenset({"model_digest"})
_HASH_SUFFIXES = ("_hash", "_digest")
_ID_NAMES = frozenset({"id", "task", "phase", "version"})
_ID_SUFFIXES = ("_id", "_ids", "_version")
_CATEGORY_NAMES = frozenset({"module", "model", "error_class", "verdict", "severity", "category", "status", "kind", "scope",
                             "decision", "reason", "event", "level"})
_CATEGORY_SUFFIXES = ("_class", "_kind")

_NUMBER = re.compile(r"-?[0-9]{1,18}(\.[0-9]{1,9})?")
_HASH = re.compile(r"(sha256:)?[0-9a-f]{8,128}")
_ID = re.compile(r"(?=.*[0-9])[A-Za-z0-9][A-Za-z0-9_.:-]{0,31}")
_CATEGORY = re.compile(r"[a-z][a-z0-9_.:-]{0,39}")
_CLASS_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,59}")  # an exception class such as ValueError
_MODEL = re.compile(r"[a-z0-9][a-z0-9_.:-]{0,39}")
_EVENT = re.compile(r"[a-z][a-z0-9_.]{0,59}")
_FIELD = re.compile(r"[a-z][a-z0-9_]{0,40}")

_SECRET_PATTERNS = [
    re.compile(r"(?i)\b(?:proxy-)?authorization\b\s*[=:]\s*[^\r\n]*"),  # the whole header value, any scheme
    re.compile(r"(?i)\b(?:set-)?cookie\b\s*[=:]\s*[^\r\n]*"),  # cookies are session secrets
    re.compile(r"(?<=://)[^\s/@]+:[^\s/@]*@"),  # user:password@ inside a URL
    re.compile(r"(?<![\w-])(?:-u|--user|--proxy-user)(?:\s+|=)\S+"),  # curl -u user:password
    re.compile(r"(?i)\b(?:basic|bearer|digest|token)\s+[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),  # API-style keys
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{16,}"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),  # JWT
    re.compile(r"(?<!hash=)(?<!digest=)(?<!sha256:)\b[A-Fa-f0-9]{40,}\b"),  # long hex (keys); a labelled hash stays
    re.compile(r"(?<!hash=)(?<!digest=)(?<!sha256:)(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{40,}={0,2}(?![A-Za-z0-9+/=])"),  # long base64
]
# A key that names a secret, in plain, JSON, dict or `=>` form, and its value (quoted values are taken whole).
_KEYWORD = (r"(?:api[_.-]?key|access[_.-]?key|private[_.-]?key|ssh[_.-]?key|encryption[_.-]?key|master[_.-]?key|"
            r"signing[_.-]?key|secret|token|p[a@]ss?w[o0]rd|passphrase|pwd|credential|session[_.-]?id|jwt|signature)")
_SECRET_KEY = re.compile(
    r"(?i)(?<![\w.-])[\"']?((?:[\w.-]{0,100}" + _KEYWORD + r"[\w.-]{0,100}|pass|sid))[\"']?"  # the key, with optional quotes
    r"\]?(\s*(?:=>|->|[=:])\s*)"  # = or : or => or ->, and a closing bracket as in [token]=abc
    r"(\"(?:[^\"\\]|\\.)*\"?|'(?:[^'\\]|\\.)*'?|\S+)"  # a quoted value (even unterminated) or one word
)
_COUNT_KEY = re.compile(r"(?i)(?:[\w.-]*_)?(?:tokens?(?:_count)?|n_tokens)")  # a number of tokens, not a secret
_NUMBER_VALUE = re.compile(r"[\"']?[0-9]{1,12}(?:\.[0-9]{1,9})?[\"']?[,}\]]*")


def _scrub_secret_key(match: re.Match[str]) -> str:
    key, value = match.group(1), match.group(3)
    if _COUNT_KEY.fullmatch(key) and _NUMBER_VALUE.fullmatch(value):
        return match.group(0)  # prompt_tokens=116: a count is fine, but only when the value really is a number
    return "<secret>"


_EMAIL = re.compile(r"[\w.%+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){0,8}")  # also "dana@localhost"; bounded, so it stays linear
_PHONE = re.compile(r"(?<![\w.])(?:\+?\d{1,3}[ .-])?(?:\(\d{2,4}\)|\d{2,4})[ .-]\d{3,4}(?:[ .-]\d{3,4})?(?![\w.])")
_BARE_PHONE = re.compile(r"(?<![\w.=:])\d{10,11}(?![\w.])")  # a bare number not written as key=value (timestamps stay)
_PATH = re.compile(
    r"(?:(?<![\w.])/(?:Users|home|private|var|tmp|Volumes)/[^\s'\"),;]+"  # absolute
    r"|[A-Za-z]:\\[^\s'\"),;]+"  # Windows
    r"|(?<![\w.])(?:~|\.{1,2})/[^\s'\"),;]+"  # home-relative and relative
    r"|(?<![\w/.])(?:data|metadata|private)/[^\s'\"),;]+)"  # project-relative private folders
)


def _path_token(match: re.Match[str]) -> str:
    return "<path:" + hashlib.sha256(match.group(0).encode()).hexdigest()[:8] + ">"


def redact(text: str) -> str:
    """Replace secrets, emails, phone numbers and file paths. Paths become a short hash (file 10 section 5)."""
    text = unicodedata.normalize("NFKC", text)  # full-width look-alikes become plain letters before matching
    if "%" in text:
        for _ in range(3):  # token%253Dabc is encoded twice
            decoded = unquote(text)
            if decoded == text:
                break
            text = decoded
        text = text.replace("+", " ")  # form encoding: token+%3D+abc
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("<secret>", text)
    text = _SECRET_KEY.sub(_scrub_secret_key, text)
    text = _EMAIL.sub("<email>", text)
    text = _PATH.sub(_path_token, text)
    text = _PHONE.sub("<phone>", text)
    return _BARE_PHONE.sub("<phone>", text)


def _kind(name: str) -> str | None:
    """'number', 'hash', 'id', 'category' for an allowed field name, else None (blocked)."""
    if name in _NUMERIC_NAMES or name.endswith(_NUMERIC_SUFFIXES):
        return "number"
    if name in _HASH_NAMES or name.endswith(_HASH_SUFFIXES):
        return "hash"
    if name in _ID_NAMES or name.endswith(_ID_SUFFIXES):
        return "id"
    if name in _CATEGORY_NAMES or name.endswith(_CATEGORY_SUFFIXES):
        return "category"
    return None


def field_allowed(name: str) -> bool:
    return _kind(name) is not None


def _clean_value(name: str, kind: str, value: Any) -> str:
    if isinstance(value, bool):
        return REDACTED  # True is not a count or a time
    if isinstance(value, int | float):
        return str(value) if kind == "number" and _NUMBER.fullmatch(str(value)) else REDACTED
    if not isinstance(value, str):
        return REDACTED
    category = _MODEL if name == "model" else _CLASS_NAME if name == "error_class" or name.endswith("_class") else _CATEGORY
    pattern = {"number": _NUMBER, "hash": _HASH, "id": _ID, "category": category}[kind]
    if kind == "hash":
        return value if pattern.fullmatch(value) else REDACTED  # a real hash is long hex, which redact() would hide
    return value if pattern.fullmatch(value) and redact(value) == value else REDACTED


def format_event(event: str, **fields: Any) -> str:
    """'event key=value ...' using only allowed fields; used by log_event and tested directly."""
    parts = [event if _EVENT.fullmatch(event) else "event"]
    for name in sorted(fields):
        shown = name if _FIELD.fullmatch(name) else "field"
        kind = _kind(name) if _FIELD.fullmatch(name) else None
        parts.append(f"{shown}={BLOCKED if kind is None else _clean_value(name, kind, fields[name])}")
    return " ".join(parts)


def log_event(logger: logging.Logger, event: str, level: int = logging.INFO, **fields: Any) -> str:
    message = format_event(event, **fields)
    logger.log(level, "%s", message)
    return message


# -- the safety net --------------------------------------------------------------------------------------------------
_original_factory: Any = None
_original_make_record: Any = None
_STANDARD_ATTRS = frozenset(logging.makeLogRecord({}).__dict__) | {"message", "asctime", "taskName"}


def _scrub_record(record: logging.LogRecord) -> None:
    try:
        message = record.getMessage()
    except Exception:  # noqa: BLE001 - a bad format string or a raising __str__ must not crash the caller
        message = "<log message unavailable>"
    message = redact(message)
    if record.exc_info and record.exc_info[0] is not None:
        message += f" error_class={record.exc_info[0].__name__}"
    record.msg, record.args = message, None
    record.exc_info, record.exc_text, record.stack_info = None, None, None


def _scrub_extras(record: logging.LogRecord) -> None:
    """Attributes added through extra={...}; Logger.makeRecord adds them after the record factory has run."""
    for name in [n for n in record.__dict__ if n not in _STANDARD_ATTRS]:
        value = record.__dict__[name]
        if isinstance(value, str):
            record.__dict__[name] = redact(value)
        elif not isinstance(value, bool | int | float | type(None)):
            record.__dict__[name] = REDACTED


def _scrubbing_make_record(self: logging.Logger, *args: Any, **kwargs: Any) -> logging.LogRecord:
    record = _original_make_record(self, *args, **kwargs)
    try:
        _scrub_extras(record)
    except Exception:  # noqa: BLE001 - never raise from the safety net
        for name in [n for n in record.__dict__ if n not in _STANDARD_ATTRS]:
            record.__dict__[name] = REDACTED
    return record


def _scrubbing_factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
    record = _original_factory(*args, **kwargs)
    try:
        _scrub_record(record)
    except Exception:  # noqa: BLE001 - the safety net must never raise; fail closed by blanking the message
        record.msg, record.args, record.exc_info, record.exc_text = "<log message unavailable>", None, None, None
    return record


def install_redaction() -> None:
    """Scrub every log record created from now on, in every logger and handler of this process."""
    global _original_factory, _original_make_record
    if _original_factory is not None:
        return
    _original_factory = logging.getLogRecordFactory()
    _original_make_record = logging.Logger.makeRecord
    logging.setLogRecordFactory(_scrubbing_factory)
    logging.Logger.makeRecord = _scrubbing_make_record  # type: ignore[method-assign]


def uninstall_redaction() -> None:
    global _original_factory, _original_make_record
    if _original_factory is None:
        return
    logging.setLogRecordFactory(_original_factory)
    logging.Logger.makeRecord = _original_make_record  # type: ignore[method-assign]
    _original_factory = _original_make_record = None

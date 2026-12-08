"""Check: no secret-looking token is committed (T-S1-09, file 10 section 4). Exit 1 and list file:line if any is found.

Usage: python project_runtime/checks/secret_scan.py [--root DIR]
Scans every file git tracks, plus new files not yet ignored, under DIR (default: the repository). The output names the file,
line and kind of pattern, never the matched text, so the scan itself cannot leak a secret into a CI log.
A line that must hold a harmless look-alike can say `secret-scan: allow` in a comment.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAX_FILE_BYTES = 2_000_000
ALLOW_MARK = "secret-scan: allow"

PATTERNS: dict[str, re.Pattern[str]] = {
    "github token": re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}"),
    "slack token": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    "aws access key id": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "json web token": re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),
    "api key (sk- style)": re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{24,}"),
    "google api key": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    "private key block": re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY(?: BLOCK)?-----"),
    "bearer token": re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/-]{24,}=*"),
    "hugging face token": re.compile(r"\bhf_[A-Za-z0-9]{30,}"),
    "stripe key": re.compile(r"\b[sr]k_live_[A-Za-z0-9]{20,}"),
    "npm token": re.compile(r"\bnpm_[A-Za-z0-9]{36}\b"),
    "pypi token": re.compile(r"\bpypi-AgE[A-Za-z0-9_-]{30,}"),
    "sendgrid key": re.compile(r"\bSG\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}"),
    "google oauth token": re.compile(r"\bya29\.[A-Za-z0-9_-]{20,}"),
    "slack webhook": re.compile(r"hooks\.slack\.com/services/T[A-Za-z0-9]+/B[A-Za-z0-9]+/[A-Za-z0-9]{16,}"),
    "password in a url": re.compile(r"(?<![a-z0-9+.-])[a-z][a-z0-9+.-]{0,20}://[^/\s:@\"']{1,64}:[^/\s@\"']{8,}@[\w.-]+"),
    "basic auth header": re.compile(r"(?i)\bauthorization:\s*basic\s+[A-Za-z0-9+/]{16,}={0,2}"),
    "secret in an env or config line": re.compile(
        r"(?im)^\s*(?:export\s+)?[\w.-]{0,100}(?:api[_-]?key|secret|token|passw(?:or)?d|passwd|credential)[\w.-]{0,100}\s*[=:]\s*"
        r"[\"']?(?=[A-Za-z0-9+/_.~-]*(?-i:[0-9A-Z]))[A-Za-z0-9+/_.~-]{16,}={0,2}[\"']?\s*$"
    ),
    "secret assigned in text": re.compile(
        r"(?i)(?<![\w.-])[\w.-]{0,100}(?:api[_-]?key|secret|token|passw(?:or)?d|credential)[\w.-]{0,100}[\"']?\s*[=:]\s*[\"'](?=[A-Za-z0-9+/_.~-]*(?-i:[0-9A-Z]))[A-Za-z0-9+/_.~-]{20,}={0,2}[\"']"
    ),
}


# Obvious test placeholders are not secrets: an alphabet run, a digit run, or a word that says so. Real tokens are random,
# so they do not contain these by accident. This keeps the scan quiet on fixtures such as "sk-abcdefghijklmnop...".
_PLACEHOLDER = re.compile(
    r"(?i)abcdefgh|12345678|example|placeholder|changeme|dummy|fake|unique-secret-phrase|SflKxwRJSMeKKF2Q|x{8,}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
)


def scan_text(text: str) -> list[tuple[int, str]]:
    """(line number, kind) for every secret-looking thing in the text. The matched text is never returned."""
    found: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if ALLOW_MARK in line:
            continue
        for kind, pattern in PATTERNS.items():
            if any(not _PLACEHOLDER.search(m.group()) for m in pattern.finditer(line)):
                found.append((number, kind))
    return found


def _files(root: Path) -> Iterator[Path]:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=root, capture_output=True, check=False,
    )
    if listed.returncode != 0:  # not a git repository: scan every file
        yield from (p for p in sorted(root.rglob("*")) if p.is_file() and ".git" not in p.parts)
        return
    for raw in listed.stdout.split(b"\0"):
        if raw:
            path = root / raw.decode("utf-8", "replace")
            if path.is_file():
                yield path


def scan_files(root: Path, files: Iterable[Path] | None = None) -> list[tuple[str, int, str]]:
    findings: list[tuple[str, int, str]] = []
    for path in files if files is not None else _files(root):
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                continue
            data = path.read_bytes()
        except OSError:
            continue
        if b"\0" in data[:4096]:  # a binary file
            continue
        for number, kind in scan_text(data.decode("utf-8", "replace")):
            findings.append((str(path.relative_to(root)), number, kind))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=str(ROOT))
    root = Path(parser.parse_args(argv).root).resolve()
    findings = scan_files(root)
    for name, number, kind in findings:
        print(f"{name}:{number}: {kind}")
    print("secret-looking tokens found:", len(findings) or "none")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())

"""Consent scope names. A scope is one named thing the person may allow; nothing is allowed by default."""

from __future__ import annotations

import re

LOCAL_SCOPES = frozenset({"store_memory", "use_in_training", "desktop_control", "crisis_resource_lookup"})
# Families whose scope looks like "family:name". Connecting an app creates none of them (D-083).
FAMILIES = frozenset({"connect", "ai_share", "drive", "docs", "calendar", "gmail", "project"})
# These always need the person's confirmation for the specific action, even when granted.
ALWAYS_CONFIRM_SCOPES = frozenset({"desktop_control"})
ALWAYS_CONFIRM_FAMILIES = frozenset({"connect", "ai_share"})
# Names that act on the outside world expire sooner (file 10 section 7).
STRONG_NAMES = ("write", "send", "share", "execute", "draft")
SHORT_TTL_DAYS = 30
LONG_TTL_DAYS = 90

_NAME = re.compile(r"[a-z0-9_-]{1,40}")
_NS = re.compile(r"[A-Za-z0-9_-]{1,64}(/[A-Za-z0-9_-]{1,64})?")  # a memory namespace: "user" or "user/space"


def is_valid_scope(scope: object) -> bool:
    if not isinstance(scope, str):
        return False
    if scope in LOCAL_SCOPES:
        return True
    family, sep, name = scope.partition(":")
    return bool(sep) and family in FAMILIES and bool(_NAME.fullmatch(name))


def needs_confirmation(scope: str) -> bool:
    return scope in ALWAYS_CONFIRM_SCOPES or scope.partition(":")[0] in ALWAYS_CONFIRM_FAMILIES


def default_ttl_days(scope: str) -> int | None:
    """Local scopes do not expire unless asked; connector-style scopes do (90 days, 30 for acting ones)."""
    family, sep, name = scope.partition(":")
    if not sep:
        return None
    return SHORT_TTL_DAYS if name.endswith(STRONG_NAMES) or family in ALWAYS_CONFIRM_FAMILIES - {"connect"} else LONG_TTL_DAYS


def is_valid_ns(ns: object) -> bool:
    return isinstance(ns, str) and bool(_NS.fullmatch(ns))

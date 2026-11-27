"""Task states, allowed transitions and errors for the project execution system (control plane).

Control plane only: this package never touches personal EQ data.
"""

from __future__ import annotations

from enum import StrEnum

MAX_ATTEMPTS = 3
STAGE_ORDER = ["S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7"]


class Status(StrEnum):
    NOT_STARTED = "not_started"
    READY = "ready"
    IN_PROGRESS = "in_progress"
    AWAITING_VERIFICATION = "awaiting_verification"
    AWAITING_APPROVAL = "awaiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"
    CANCELLED = "cancelled"


S = Status
TRANSITIONS: dict[Status, set[Status]] = {
    S.NOT_STARTED: {S.READY, S.BLOCKED, S.CANCELLED},
    S.READY: {S.IN_PROGRESS, S.BLOCKED, S.CANCELLED, S.NOT_STARTED},  # back to not_started if a gate closes
    S.IN_PROGRESS: {S.AWAITING_VERIFICATION, S.FAILED, S.BLOCKED, S.CANCELLED},
    S.AWAITING_VERIFICATION: {S.COMPLETED, S.AWAITING_APPROVAL, S.FAILED, S.IN_PROGRESS},
    S.AWAITING_APPROVAL: {S.COMPLETED, S.IN_PROGRESS, S.CANCELLED},
    S.FAILED: {S.READY, S.BLOCKED, S.CANCELLED},
    S.BLOCKED: {S.READY, S.CANCELLED},
    S.COMPLETED: {S.IN_PROGRESS},  # reopen only, with a reason (counted)
    S.CANCELLED: set(),
}

ACTIVE = {S.IN_PROGRESS, S.AWAITING_VERIFICATION, S.AWAITING_APPROVAL}
REMAINING = {S.NOT_STARTED, S.READY}


class ProjectError(Exception):
    """Base class."""


class TransitionError(ProjectError):
    """A state change that the rules do not allow."""


class EvidenceError(ProjectError):
    """Evidence is missing, stale or not independent."""


class AuthorityError(ProjectError):
    """The actor is not allowed to do this (for example an agent trying to approve)."""

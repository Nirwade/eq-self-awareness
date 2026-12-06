# T-S1-02 independent review v3 (messages.py sha256 a9b7edb9..., test_messages.py sha256 2a536415...)

Checks run: `uv run pytest -q` = 1547 passed, 8 xfailed. `uv run ruff check .` = all checks passed.

## 1. Private logging
Probed (probe_msg4.py): repr, str, format, %s, f-string, !r, !a, pprint, reprlib, repr of list/dict/tuple holding a message, logging.info with %s/%r and `extra`, exception text and traceback text (bad modality, bad day, bad state label, bad checkpoint content), pickle round trip (repr of the loaded copy), deepcopy, dataclasses.replace, FrozenDict inside a message, nested parts (Cue, CauseHypothesis, RetrievedItem, GraphChange). None leaked. A Cue subclass is refused as a part (exact-type rule).
Paths that still show content, all deliberate or outside the claim: `dataclasses.asdict`, `msg.__dict__`, `dict.__repr__(frozen_dict)`, repr of a raw field like `msg.memories` (a tuple of plain strings), and a developer's own subclass of a Message declared with a default `@dataclass` (it regenerates a field repr; confirmed). The last is the only real hole; it needs a deliberate subclass outside MESSAGE_TYPES. Message `id` and `source` are caller-chosen strings and are printed.
src audit: no logging of message content. eq_ui/server.py only prints a startup line; CLIs print their own records (memory content in eq_memory/cli.py is an explicit user command, not message logging).
Not serious: add `__init_subclass__` check or a test that every class in `eq_core.messages` uses repr hiding (non-serious).

## 2. Stored vs retrieved
existing_memory / newly_stored (+ written_by) / newly_retrieved are clear, complete and consistent between code, 02 note (2.3) and 09 provenance tags; R-P26-16 is met as far as a tag can be. No leftover `"stored"` in src or docs (only the test that it is rejected; the doc test also forbids `` `stored` ``).
Non-serious gaps: (a) a whitespace-only `written_by` on existing_memory/newly_retrieved is accepted (the rule uses `.strip()`, so "   " counts as empty; "must be empty" is not literally enforced); (b) `written_by` is only a non-empty string; it is not checked to be a MemoryWrite id (cannot be, at message level; belongs to the module that builds the result); (c) `Observation.memories` is a tuple of plain strings with no origin, so a consumer cannot tell stored from newly stored there. Worth a note in the decision log for the module that fills it.

## 3. Mixed feelings
Spec 09 section 2.6 text and code agree. Checked by mutation and by reading: two leading known states, unknown never counted, second >= 0.2 and gap < 0.1, band lowered one level, confidence == band. The spec's three examples pass in the test, and the 0.38/0.32 unknown/0.30 anxiety example gives mixed with band `unknown`.
"Low goes to unknown" is a sensible, consistent reading (the next level down in the ordered scale), but it yields a named label with band `unknown`, which is a user-visible product choice. I recommend recording it in DECISION_LOG and telling the user; not a blocker.
Float edge: 0.35/0.25-type gaps sit on the 0.1 boundary and rely on float arithmetic; no tolerance. Non-serious.

## 4. Test strength (mutation, 21 mutants in a scratch copy)
Caught (16): Checked.__repr__ removed; Message.__repr__ showing fields; FrozenDict.__repr__ removed; repr=True on Cue, RetrievedItem, GraphChange, CauseHypothesis, UserTurn; written_by rule off / only-required / only-forbidden; ORIGINS gaining "stored"; ORIGINS losing newly_retrieved; low floor changed; confidence==band off.
Survived (5):
- repr=True on Checkpoint and RetrievalResult: equivalent in practice, because their only free content sits in a FrozenDict or in parts whose repr is hidden, so nothing leaks. Not a gap.
- Mixed rule uses unknown as one of the top two; threshold 0.2 changed to 0.3; gap 0.1 changed to 0.2: NOT caught. The test examples do not pin the very reading this round agreed. Missing cases: stress 0.40 / unknown 0.35 (must not be mixed); second state exactly 0.2 and just under; gap just under and just over 0.1. Non-serious for the criteria (the code is correct) but the agreed reading is only half protected; fix by adding those cases.
- `_copy` error text including the underlying exception: not caught (my mutant; the test only checks the error type, not that its text is clean). Minor.

## Verdict: PASS
Serious findings: none.
Non-serious, recommended: (1) add boundary and "unknown never counts" tests for mixed; (2) guard Message subclasses against default repr; (3) decide on whitespace written_by; (4) record low->unknown in DECISION_LOG.

# Code review T-S1-01 Core hardening - verdict: NO
Reviewed: git diff 992cefc..HEAD (src/eq_core, src/eq_self/pipeline.py, tests). Python 3.12.14.
Ran: pytest (core, prototype defects, review/dashboard, project runtime): 82 passed, 8 xfailed. ruff on src tests project_runtime: clean.
Probes: probe_core.py, probe_leak.py, probe_leak2.py, mutate.py (on a copy) in the scratchpad review folder.

## Important
I1. Live-id registry loses updates under normal garbage collection, so dead ids stay "existing".
    src/eq_core/signal.py:32-44 (`_forget`, `_register` do read-modify-write on `_live`).
    The finalizer of a signal freed by the cyclic GC can run on the same thread between `_live.get` and the store.
    `_lock` is an RLock (line 29), so it does not exclude this re-entry; `_register` then writes a stale count + 1.
    Scenario (documented feature, replace() copies share an id): base = Signal("x"); 5000 times: box={"c": replace(base)}; box["self"]=box;
    del box. Then del base; gc.collect() x5. Default thresholds (700,10,10): in 20 of 20 runs the id still "existed" with 0 live
    Signal objects (phantom counts about 2000), and Link(dead_id, dead_id, 0.5) was accepted. Reusing one typed id in cyclic
    payloads leaves up to 19484 phantom counts of 20000 (probe_core.py section 1). With one fresh id per group held until all
    copies exist, 0 of 100000 leaked, so the trigger is registering an id while another object with that id is pending garbage.
    Effect: breaks criteria 2 and 6 (link to a non-existing id accepted) and the "does not grow without bound" comment (line 28):
    the entry is never removed. No test exercises it.
    Direction: do not read-modify-write from a finalizer (e.g. per-object keys per id with atomic dict ops, or queue dead ids and
    drain them in one place that cannot be re-entered). Add the loop above as a test.

## Minor
M1. signal.py:90-96: "existing" means "not yet collected". An unreachable signal in a reference cycle is accepted until gc runs
    (probe section 2). Validity also depends on who still holds a reference (bus history limit, locals).
M2. Two unrelated signals may carry the same typed id (also replace(s, kind=...)); a link to it is ambiguous. Nothing rejects it.
M3. dataclasses.replace(link, weight=...) raises LinkError once the end signals are gone, while copy/deepcopy/pickle of the same
    link succeed without validation. Rows loaded from storage cannot be built with Link(...) unless the signals are alive.
M4. src/eq_self/recognize.py:22 uses band_for(p), not dist.band(): a cue with strength 0.0 gives label "unknown", band "high"
    (reproduced by calling recognize() directly; extract_cues never produces 0.0 today). Contradicts spec 09 section 1 rule 6.
M5. uncertainty.py: only from_scores validates. Distribution({"a": nan}).band() and band_for(nan) both return "high".
    from_scores({"a": 10**400}) raises OverflowError and {"a": None} raises TypeError instead of ValueError.
M6. tests/test_core_hardening.py:89: the clock test checks only the timestamp. Removing `today = self.clock.today()` from
    pipeline.py still gives 53 passed, 8 xfailed (mutation D). Also run(now=X) with a clock takes `today` from the clock, not X.

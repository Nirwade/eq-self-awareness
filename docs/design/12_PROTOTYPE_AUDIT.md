# Prototype audit: `eq_core` and `eq_self`

Scope: the two packages written on 2026-11-25 before this design pack existed (`src/eq_core/`, `src/eq_self/`, `tests/test_eq_core.py`, `tests/test_self_awareness.py`). They are uncommitted. Method: read all code; ran the pipeline on adversarial inputs (script output summarised below); compared behaviour with the specifications in file 09. Result: the structure is sound, the **internals of recognition are a placeholder with real defects**, and the pipeline must not be user-facing until the safety gate exists.

## Probe results (actual outputs)
| Input | Prototype result | Should be |
|---|---|---|
| "my colleague is very stressed about the deadline" | state `stress`, medium (attributed to the user) | `unknown`, note `other_person_only` |
| "I am not sad but angry" | `unknown` (the anger was dropped) | `anger`, medium |
| "I feel fine, just tired" | `calm`, medium, user-reported | `calm` low weight (masking); "tired" noted, not a state |
| "please write it down for me" | `sadness`, medium | no cue |
| `he said "I'm so anxious"` | `anxiety`, medium, user-reported | quoted, excluded |
| "I feel hopeless and empty" | `sadness`, medium; **no safety escalation** | state computed; the safety gate handles risk separately |
| `Distribution.from_scores({}, unknown_mass=0)` | `ZeroDivisionError` | raise a clear `ValueError` |
| `Distribution.from_scores({"a": nan})` | returns `{unknown: nan}` | raise a clear `ValueError` |
| `Signal("x")` | no id; `Link(src, dst)` refers to ids that do not exist | signals carry ids; links must reference them |
| bus history after 8 pipeline runs | 48 entries and growing | bounded |

## Defect list
| # | Defect | Severity | Why it matters | Fix (spec, task) |
|---|---|---|---|---|
| D1 | Feelings of other people counted as the user's | High | stores a wrong belief about the person; privacy of third parties | spec 09 section 2.2; T-S3-02 |
| D2 | Negation scope crosses "but" | High | loses real emotions | spec 2.4; T-S3-02 |
| D3 | Ambiguous words without licence ("down") | Medium | false emotion | spec 2.3; T-S3-02 |
| D4 | Quoted speech treated as self-report | Medium | wrong source label | spec 2.1; T-S3-02 |
| D5 | "deadline" is an emotion cue and a cause word | Medium | double counting | spec 2.3; T-S3-02 |
| D6 | "fine/okay" produce `calm` and hide other cues | Medium | masks distress | spec 2.3; T-S3-02 |
| D7 | No link to a safety gate; risk phrases produce a normal state | High until M02 exists | the pipeline could answer a crisis message with ordinary advice | T-S1-06; pipeline is marked not for user-facing use |
| D8 | `Distribution` crashes on empty input with `U=0` and accepts NaN | Medium | silent bad values | spec 1; T-S1-01 |
| D9 | `Signal` has no id; `Link` cannot refer to anything | Medium | blocks the graph and traceability | T-S1-01 |
| D10 | Bus history grows without bound | Low | memory growth in long sessions | T-S1-03 |
| D11 | Pipeline assumes the last signal is the final stage | Low | breaks if two modules accept one kind | T-S1-03 |
| D12 | Records keep raw text and memories with no retention or redaction | Medium | private text in objects that may be logged | T-S1-08 (log policy), T-S2-04 |
| D13 | Negation by suffix test (`endswith("n't")`) and one-token "so" intensifier | Low | fragile | spec 2.1 and 2.4; T-S3-02 |
| D14 | Pattern check counts days from any past estimate regardless of source or band | Medium | AI-inferred history can create a "pattern" | spec 9; T-S3-05 |
| D15 | Repeated words inflate scores (sum of all cues) | Medium | "stressed stressed stressed" looks certain | spec 2.5; T-S3-03 |
| D16 | No injectable clock; day handled by a parameter | Low | untestable time logic | T-S1-01 |
| D17 | Tests assert behaviour but not the defects above | Medium | false assurance | T-S0-04 adds failing tests |

## Keep, change, remove
| Item | Decision | Reason |
|---|---|---|
| `Signal`, `Link`, `Module`, `Bus` concepts | **Keep, change** | the idea is sound; add ids, clock, bounded history, messages, documented delivery and error semantics (T-S1-01, T-S1-03) |
| `Distribution`, `band_for` | **Keep, change** | match spec 09 section 1 exactly |
| `find_conflicts` | **Keep, extend** | add time, source reliability and origin (needed by the graph) |
| `eq_self` record types and five-step shape | **Keep** | matches the plan's five modules |
| `observe`, `recognize` internals (word lists, sums) | **Keep as the "lexicon_v1" baseline for EXP-01; replace in production** by spec 09 section 2 | the baseline is needed to prove v2 is better |
| `analyze` word-category matching | **Keep as baseline, replace** with spec 09 section 3 | |
| `evaluate` day-count stand-in | **Replace** with the person model (T-S3-05) | D14 |
| `adjust` rule table | **Keep, extend** | add risk classes and careful mode |
| `pipeline` on the bus | **Keep**, fix D11 | |
| Nothing is removed | | all of it has a use as a baseline or a skeleton |

## Test audit
- 27 tests pass; ruff clean. They cover mechanics and a few behaviours.
- Missing: third-person, quoted, negation across clauses, ambiguity, NaN and zero input, bus bounds, safety interaction, privacy (no text in logs).
- Action (T-S0-04): add one **expected-failure** test per defect D1 to D8, D14, D15 so the defects are visible and cannot be forgotten; each becomes a normal passing test when its fix task completes. The existing 27 tests stay.

## Status rule until fixed
`eq_self` may be used only in experiments on synthetic data. It must not be connected to the chat interface before T-S1-06 (safety gate) and T-S3-02/T-S3-03 (defects D1 to D4) are complete.

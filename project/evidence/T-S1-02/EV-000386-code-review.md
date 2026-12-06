# T-S1-02 independent review v4
Runs: pytest 1566 passed, 8 xfailed; ruff clean. messages.py and test_messages.py are the only untracked src/tests files.

Fixes verified:
- Repr pin: a plain `@dataclass` subclass of Cue (with an extra field) and of UserTurn (repr=True) print `C(<content hidden>)` and `U(id=..., source=...)`. All earlier leak probes (repr/str/format/pprint/logging/pickle/exceptions/tracebacks) still clean. Remaining content paths are deliberate: asdict, __dict__, dict.__repr__ of a frozen map, repr of a raw field such as Observation.memories.
- written_by: "   " on existing_memory/newly_retrieved is now rejected; blank on newly_stored rejected.
- Mixed rule with tolerance: 0.5 vs 0.4 (gap 0.0999..98) is correctly not mixed; spec and code agree.

Mutation (20 mutants, scratch copy, since deleted): 18 caught, including repr pin removed, Message.__init_subclass__ chain broken, gap 0.1->0.2, second 0.2->0.3, no tolerance on the gap, both tolerance signs wrong, unknown counted, whitespace written_by allowed, blank newly_stored allowed, written_by rule off, container error chain/text leaking (two ways), FrozenDict repr removed, Message repr showing fields, low floor, mixed with one known state.
Survived 2, both non-serious: (a) no tolerance on the 0.2 second-state edge: the inputs are literals, so the edge rarely matters in practice; no test pins it. (b) `<=` instead of `<` on the gap: equivalent within tolerance.

Non-serious remaining: the spec 09 section 2.6 does not mention the tolerance that the code and D-085 do (spec says only "differ by less than 0.1"); one added sentence would make them identical.

## Verdict: PASS
Serious findings: none.

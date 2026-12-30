"""Step 4, Evaluate: what could this state do to reasoning and behaviour, and is it a pattern?

Every sentence comes with its source (design 32, `docs/research/AFFECT_IMPACT_SOURCES.md`). Sentences found only as a
link between people say so. This step never decides a pattern by counting: it is told which states the person model
holds as ongoing.
"""

from __future__ import annotations

from dataclasses import replace

from eq_self.record import Citation, Impact, SelfRecord, StateEstimate

LINK_LABEL = " (a link between people, not proof about today)"


def _tested(line: str, source: str, link: str) -> Citation:
    return Citation(line, "tested", source, link)


def _link(line: str, source: str, link: str) -> Citation:
    return Citation(line + LINK_LABEL, "link", source, link)


_REASONING = {
    "stress": (
        _tested("may decide before looking at all the options",
                "Keinan 1987", "https://doi.org/10.1037//0022-3514.52.3.639"),
    ),
    "anger": (
        _tested("may judge risks as lower and take more of them",
                "Lerner & Keltner 2001", "https://doi.org/10.1037//0022-3514.81.1.146"),
        _tested("may lean on mental shortcuts", "Bodenhausen 1994",
                "https://www.kellogg.northwestern.edu/academics-research/research/detail/1994/"
                "negative-affect-and-social-perception-the-differential-impact-of/"),
        _link("people who anger easily more often see hostile intent",
              "Quan et al. 2022", "https://pmc.ncbi.nlm.nih.gov/articles/PMC8790055/"),
    ),
    "anxiety": (
        _link("people high in anxiety tend to judge bad events as more likely",
              "Booth & Sharma 2021", "https://doi.org/10.1016/j.jbtep.2021.101672"),
    ),
    "sadness": (
        _link("people with depressive symptoms tend to read unclear events negatively",
              "Everaert et al. 2017", "https://doi.org/10.1016/j.cpr.2017.09.005"),
    ),
}
_BEHAVIOUR = {
    "anxiety": (
        _link("more anxious people tend to check more",
              "Wake et al. 2022", "https://doi.org/10.1016/j.ijpsycho.2022.06.011"),
        _link("people with anxiety disorders often seek reassurance",
              "Rector et al. 2019", "https://doi.org/10.1016/j.janxdis.2019.102109"),
        _link("people with anxiety disorders tend to avoid risk",
              "Charpentier et al. 2017", "https://doi.org/10.1016/j.biopsych.2016.12.010"),
    ),
    "sadness": (
        _link("low mood goes together with postponing",
              "Nie et al. 2025", "https://pmc.ncbi.nlm.nih.gov/articles/PMC12588926/"),
    ),
}


def evaluate(state: StateEstimate, patterns: frozenset[str] = frozenset()) -> Impact:
    if state.label == "unknown" or state.band in ("unknown", "low"):
        return Impact((), (), False, "Not enough evidence to say how this affects reasoning.")
    pattern = state.label in patterns
    note = (f"'{state.label}' is something the person confirmed as ongoing; today's estimate is still a guess."
            if pattern else f"'{state.label}' is treated as a passing state, not part of who the person is.")
    reasoning, behaviour = _REASONING.get(state.label, ()), _BEHAVIOUR.get(state.label, ())
    return Impact(tuple(c.line for c in reasoning), tuple(c.line for c in behaviour), pattern, note,
                  reasoning + behaviour)


def run(record: SelfRecord, patterns: frozenset[str] = frozenset()) -> SelfRecord:
    if record.state is None:
        raise ValueError("evaluate needs a state")
    return replace(record, impact=evaluate(record.state, patterns))

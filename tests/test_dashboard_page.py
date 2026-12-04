"""Rules of the dashboard runtime that the page source must follow.

The runtime does not run a drawing while it is under the `hidden` attribute, so a
drawing can never show itself or its container. Breaking that rule left the task
and requirement details permanently invisible (found by independent review, EV-000174).
"""

import re
from html.parser import HTMLParser
from pathlib import Path

PAGE = (Path(__file__).resolve().parents[1] / "project" / "page" / "index.html").read_text()
DRAWERS = ("task-drawer", "task-hint", "task-actions", "req-drawer", "req-hint")


class _Elements(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = []

    def handle_starttag(self, tag, attrs):
        self.found.append(dict(attrs))


def _elements():
    parser = _Elements()
    parser.feed(PAGE)
    return parser.found


def _body(start):
    """Source from `start` up to the next line that begins a new top-level statement."""
    begin = PAGE.index(start)
    return PAGE[begin : PAGE.index("\n});", begin)]


def test_no_drawing_is_stored_hidden():
    assert [e for e in _elements() if "data-draw" in e and "hidden" in e] == []


def test_no_drawing_tries_to_unhide_itself():
    assert re.findall(r"\bel\.hidden\s*=", PAGE) == []


def test_one_function_opens_the_detail_panels():
    body = _body("function openPanels")
    for panel in DRAWERS:
        assert panel in body


def test_panels_are_opened_before_their_drawing_is_requested():
    for choose, drawing in (("ST.sel = d.id; openPanels();", "d_task"), ("ST.rsel = d.id; openPanels();", "d_req")):
        line = next(x for x in PAGE.splitlines() if choose in x)
        assert line.index("openPanels()") < line.index(f"dash.draw('{drawing}')")
    show = _body("function show(tab)")
    assert show.index("openPanels()") < show.index("dash.draw(n)")


def test_task_details_show_review_and_visual_check_status():
    assert "review: t.review, visual: t.visual" in PAGE
    assert "'Independent review: ' + t.review + ' · Visual check: ' + t.visual" in PAGE

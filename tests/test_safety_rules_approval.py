"""The personal-use approvals of the two safety rule lists (AP-00007, 2026-12-08, D-088, and for patterns.yaml the
re-approval of 2026-12-13, D-092) cover exactly these files.

If this test fails, a rule file changed after Shashi approved it. The approval is void: do not just update the hash.
Show the change to Shashi, get a new approval (approve-scope), then update the pinned values and the status text.
Public use needs T-S7-R1 (D-087) either way.
"""

import hashlib
from pathlib import Path

RULES = Path(__file__).resolve().parent.parent / "src" / "eq_safety" / "rules"
APPROVED_SHA256 = {
    "patterns.yaml": "324a9fbc1654972b1231066dd2b33508471e36e8f4ad5eaadc4198a2f4d7cd7f",
    "output_rules.yaml": "62bf149de89b1a15fcc9acaca2dfce562465f22b62e196ff9b6406919f23767e",
}


def test_rule_files_are_exactly_the_ones_shashi_approved():
    for name, expected in APPROVED_SHA256.items():
        assert hashlib.sha256((RULES / name).read_bytes()).hexdigest() == expected, f"{name} changed after approval"

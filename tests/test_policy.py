import json
from dataclasses import replace
from pathlib import Path

import pytest

from backend.policy import Intent, Situation, VERSION, reference

VECTORS = json.loads(Path("tests/vectors/phase3-policy.json").read_text())


@pytest.mark.parametrize("key,changes,intent,action,reason", VECTORS["cases"])
def test_reference(key, changes, intent, action, reason):
    assert VECTORS["version"] == VERSION
    assert VECTORS["notes"][intent]
    state = replace(Situation(**VECTORS["default"]), **changes)
    assert reference(state, Intent(intent)) == (action, reason)


@pytest.mark.parametrize("blocked", [
    {"complete": False}, {"online": False}, {"historical": True},
    {"registered": False}, {"injected": True}, {"leakage": 2},
])
def test_no_override(blocked):
    for intent in Intent:
        for alerts in range(4):
            state = replace(Situation(1, alerts), **blocked)
            assert reference(state, intent)[0] == "REVIEW"

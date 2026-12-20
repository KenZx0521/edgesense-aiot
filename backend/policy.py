"""P3-10 reference labels only. No MQTT client or command generation."""
from dataclasses import dataclass
from enum import StrEnum

VERSION = "handover-v1"


class Intent(StrEnum):
    ROUTINE = "routine"
    DETAILS = "details"
    MANUAL = "manual"
    CONFLICT = "conflict"


@dataclass(frozen=True)
class Situation:
    leakage: int | None
    alerts_in_three: int
    complete: bool = True
    online: bool = True
    historical: bool = False
    registered: bool = True
    injected: bool = False


def reference(state: Situation, intent: Intent):
    """An annotator supplies the note's meaning, not a learned classifier."""
    if not state.registered or state.injected:
        return "REVIEW", "untrusted_source"
    if not state.complete:
        return "REVIEW", "missing_frames"
    if not state.online:
        return "REVIEW", "offline"
    if state.historical:
        return "REVIEW", "historical"
    if state.leakage == 2:
        return "REVIEW", "severe"
    if (state.leakage not in (0, 1) or not 0 <= state.alerts_in_three <= 3
            or intent not in (Intent.ROUTINE, Intent.DETAILS)):
        return "REVIEW", "manual_or_unclear"
    if state.leakage == 0:
        if intent == Intent.DETAILS:
            return "REVIEW", "conflict"
        return "KEEP", "normal"
    if intent == Intent.DETAILS:
        return "BOOST", "requested_details"
    if state.alerts_in_three >= 2:
        return "REVIEW", "recurring"
    return "KEEP", "observe"

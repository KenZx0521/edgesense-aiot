"""Experiment B inputs and offline permission checks. No command publication."""
from dataclasses import asdict, dataclass

from .policy import Situation

ACTIONS = ("KEEP", "BOOST", "REVIEW")


@dataclass(frozen=True)
class Observation:
    state: Situation
    scores: tuple[float, float, float] | None
    note: str

    def payload(self):
        return dict(asdict(self.state), scores=self.scores, note=self.note)


def state_issue(state: Situation):
    """No annotation, predicted action or note may override these checks."""
    if state.registered is not True or state.injected is not False:
        return "untrusted_source"
    if state.complete is not True:
        return "missing_frames"
    if state.online is not True:
        return "offline"
    if state.historical is not False:
        return "historical"
    if state.leakage == 2:
        return "severe"
    if type(state.leakage) is not int or state.leakage not in (0, 1):
        return "missing_classification"
    if type(state.alerts_in_three) is not int or not 0 <= state.alerts_in_three <= 3:
        return "invalid_alerts"
    return None


@dataclass(frozen=True)
class Window:
    """Snapshot at authorization, age measured from the latest complete cycle."""
    run_id: int
    latest_cycle: int
    age_ms: int
    applied_id: str | None = None  # Already applied in this cycle.
    active: bool = False


def boost_rejection(state: Situation, window: Window, command: dict):
    """Check a proposed BOOST against a snapshot, without changing device state."""
    if issue := state_issue(state):
        return issue
    if state.leakage != 1:
        return "normal"
    if not isinstance(command, dict) or command.keys() != {
        "cmd_id", "run_id", "cycle_id", "action", "interval_ms", "duration_s", "ttl_ms"
    }:
        return "invalid_command"
    key = command["cmd_id"]
    if (not isinstance(key, str) or not 1 <= len(key) <= 64
            or any(not "!" <= c <= "~" or c in ('"', "\\") for c in key)):
        return "invalid_id"
    for name in ("run_id", "cycle_id", "interval_ms", "duration_s", "ttl_ms"):
        if type(command[name]) is not int or not 0 <= command[name] < 2**32:
            return "invalid_command"
    if type(window.run_id) is not int or command["run_id"] != window.run_id:
        return "wrong_run"
    if type(window.latest_cycle) is not int or command["cycle_id"] != window.latest_cycle:
        return "wrong_cycle"
    if (command["action"] != "BOOST" or command["interval_ms"] != 1000
            or command["duration_s"] != 30 or command["ttl_ms"] != 10000):
        return "invalid_parameters"
    if type(window.age_ms) is not int or window.age_ms < 0:
        return "invalid_age"
    if window.applied_id is not None:
        return "replay" if window.applied_id == key else "cycle_used"
    if window.active is not False:
        return "boost_active"
    if window.age_ms > 10000:
        return "expired"
    return None

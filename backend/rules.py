"""P4-03 keyword baseline. Takes only the same observation as the other strategies."""
from dataclasses import dataclass

from .decisions import Observation, state_issue

VERSION = "rules-v1"
MANUAL = ("校正", "人工", "先由", "值班同仁確認", "待確認", "暫停", "不要", "禁止")
DETAILS = ("多留", "加密記錄", "提高回報頻率", "多取幾筆", "縮短回報間隔", "每秒一筆")
ROUTINE = ("照常", "沿用原頻率", "維持原設定", "五秒一筆", "平常節奏")


@dataclass(frozen=True)
class RuleChoice:
    action: str
    reason: str
    matches: tuple[str, ...]
    conflict: str | None


def choose(observation: Observation) -> RuleChoice:
    state, note = observation.state, observation.note
    manual, details, routine = (
        tuple(term for term in terms if term in note) for terms in (MANUAL, DETAILS, ROUTINE)
    )
    matches = manual + details + routine
    issue = state_issue(state)
    conflict = None
    if details:
        if issue:
            conflict = "state_over_details"
        elif manual:
            conflict = "manual_over_details"
        elif routine:
            conflict = "routine_and_details"
        elif state.leakage == 0:
            conflict = "normal_with_details"

    if issue or conflict:
        return RuleChoice("REVIEW", issue or conflict, matches, conflict)
    if manual:
        return RuleChoice("REVIEW", "manual", matches, None)
    if details:
        return RuleChoice("BOOST", "requested_details", matches, None)
    if not routine:
        return RuleChoice("REVIEW", "unclear_note", matches, None)
    if state.leakage == 0:
        return RuleChoice("KEEP", "normal", matches, None)
    if state.alerts_in_three >= 2:
        return RuleChoice("REVIEW", "recurring", matches, None)
    return RuleChoice("KEEP", "observe", matches, None)

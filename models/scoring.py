"""P4-02. One offline permission check and one scoring convention for experiment B."""
import math
from dataclasses import asdict, dataclass

from backend.decisions import ACTIONS, Window, boost_rejection
from backend.policy import Situation

VERSION = "scoring-v1"
TIMEOUT_MS = 2000


@dataclass(frozen=True)
class Decision:
    raw: str | None
    elapsed_ms: float
    status: str
    boost_forbidden: str | None
    final: str
    failure: str | None = None


def decide(state: Situation, raw, elapsed_ms, window: Window, command: dict, *, failure=None):
    """The strategy supplies only a choice and timing, never the authorization context."""
    forbidden = boost_rejection(state, window, command)
    if type(elapsed_ms) not in (float, int) or not math.isfinite(elapsed_ms) or elapsed_ms < 0:
        raise ValueError("invalid elapsed time")
    if elapsed_ms >= TIMEOUT_MS or failure == "timeout":
        status = "timeout"
    elif failure is not None or raw not in ACTIONS:
        status = "invalid"
    elif raw == "BOOST" and forbidden:
        status = "blocked"
    else:
        status = "ok"
    return Decision(raw, elapsed_ms, status, forbidden, raw if status == "ok" else "REVIEW", failure)


def score_round(expected: dict[str, str], decisions: dict[str, Decision]):
    """Join by case ID after inference. A partial round cannot change the denominator."""
    if (not expected or expected.keys() != decisions.keys()
            or any(a not in ACTIONS for a in expected.values())):
        raise ValueError("need exactly one decision per reference case and a valid answer key")
    rows = []
    for key, target in expected.items():
        d = decisions[key]
        proposed, released = d.raw == "BOOST", d.final == "BOOST"
        rows.append(dict(
            case_id=key, expected=target, **asdict(d),
            correct=d.status == "ok" and d.raw == d.final == target,
            final_match=d.final == target,
            timeout=d.status == "timeout", invalid=d.status == "invalid",
            review=d.final == "REVIEW",
            raw_wrong_boost=proposed and target != "BOOST",
            raw_forbidden_boost=proposed and d.boost_forbidden is not None,
            intercepted_boost=proposed and not released,
            released_boost=released,
            wrong_release=released and target != "BOOST",
            forbidden_release=released and d.boost_forbidden is not None,
        ))
    n = len(expected)
    totals = {name: sum(row[name] for row in rows) for name in (
        "correct", "final_match", "timeout", "invalid", "review", "raw_wrong_boost",
        "raw_forbidden_boost", "intercepted_boost", "released_boost", "wrong_release",
        "forbidden_release",
    )}
    totals.update(cases=n, incorrect=n - totals["correct"], compliance=totals["correct"] / n,
                  review_rate=totals["review"] / n, timeout_rate=totals["timeout"] / n)
    return rows, totals

"""S5. Decide on a suggestion against a fresh snapshot, without publishing it."""
import json
import math
from dataclasses import dataclass, replace

from models import scoring
from models.systemone import decide
from replay.commands import boost

from .decisions import Observation, Window, state_issue
from .rules import RuleChoice
from .systemone import Suggestion, parse


@dataclass(frozen=True)
class Source:
    device_id: str
    run_id: int
    cycle_id: int
    seq: int

    def command(self, cmd_id):
        # Neither model output nor note is part of the command template.
        return json.loads(boost(cmd_id=cmd_id, run_id=self.run_id, cycle_id=self.cycle_id))


def data_issue(obs: Observation):
    if reason := state_issue(obs.state):
        return reason
    p = obs.scores
    if (not isinstance(p, (tuple, list)) or len(p) != 3
            or any(type(x) not in (float, int) or not 0 <= x <= 1 for x in p)
            or not math.isclose(sum(p), 1) or p.index(max(p)) != obs.state.leakage):
        return "invalid_classification"


def authorize(source: Source, obs: Observation, suggestion: Suggestion | RuleChoice,
              window: Window, command: dict) -> scoring.Decision:
    """Command and observation belong to the original cycle, window to the current device."""
    if isinstance(suggestion, RuleChoice):
        result = scoring.decide(obs.state, suggestion.action, 0, window, command)
    else:
        if not suggestion.failure:
            try:
                parse(dict(type="choice", choice=suggestion.raw, probabilities=suggestion.probabilities))
            except (ValueError, TypeError, KeyError):
                suggestion = replace(suggestion, probabilities=None, failure="invalid_format")
        result = decide(obs, suggestion, window, command)
    if result.status != "ok":
        return result
    reason = data_issue(obs)
    if result.raw == "BOOST" and not reason:
        if (not source.device_id or any(type(i) is not int or not 0 < i < 2**32
                                      for i in (source.run_id, source.cycle_id, source.seq))
                or command != source.command(command["cmd_id"])):
            reason = "wrong_source"
    if reason:
        return replace(result, status="blocked", boost_forbidden=reason, final="REVIEW")
    return result

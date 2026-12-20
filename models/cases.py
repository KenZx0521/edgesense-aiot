"""P4-01. Audit both partitions. Only development observations go to strategies."""
import csv
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import fields
from difflib import SequenceMatcher
from itertools import product
from pathlib import Path

from backend.decisions import ACTIONS, Observation
from backend.policy import Intent, Situation, reference

ROOT = Path("data/policy")
STATE_FIELDS = {f.name for f in fields(Situation)}
NEAR = 0.75


def observation(row):
    if row.keys() != STATE_FIELDS | {"scores", "note"}:
        raise ValueError("unexpected observation fields")
    state = Situation(**{k: row[k] for k in STATE_FIELDS})
    if (type(state.alerts_in_three) is not int or not 0 <= state.alerts_in_three <= 3
            or any(type(row[k]) is not bool for k in STATE_FIELDS - {"alerts_in_three", "leakage"})):
        raise ValueError("invalid device state")
    scores, note = row["scores"], row["note"]
    if (not isinstance(note, str) or not note.strip()
            or any(action in note.upper() for action in ACTIONS)):
        raise ValueError("missing note or exposed action")
    if state.leakage is None:
        if scores is not None:
            raise ValueError("scores without classification")
    elif (type(state.leakage) is not int or not state.complete or not state.registered
          or not isinstance(scores, list) or len(scores) != 3
          or any(type(p) not in (int, float) or not 0 <= p <= 1 for p in scores)
          or not math.isclose(sum(scores), 1) or scores.index(max(scores)) != state.leakage):
        raise ValueError("inconsistent classification")
    return Observation(state, tuple(scores) if scores is not None else None, note)


def _inputs(part):
    cases = {}
    with (ROOT / f"{part}.jsonl").open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            key = row.pop("case_id")
            if not key or key in cases:
                raise ValueError(f"duplicate or missing case ID: {key}")
            cases[key] = observation(row)
    return cases


def _answers(part):
    answers = {}
    with (ROOT / f"{part}_answers.csv").open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            key = row.pop("case_id")
            if key in answers or not row["family"]:
                raise ValueError(f"invalid annotation: {key}")
            answers[key] = row
    return answers


def development():
    return _inputs("dev")


def development_key():
    return {key: row["expected"] for key, row in _answers("dev").items()}


def audit():
    """Check authored annotations against P3, never run inference on the holdout."""
    summary, families, notes = {}, {}, {}
    seen = set()
    for part, size in (("dev", 10), ("holdout", 20)):
        cases, answers = _inputs(part), _answers(part)
        if cases.keys() != answers.keys() or seen.intersection(cases):
            raise ValueError(f"{part}: mismatched IDs or overlap")
        seen.update(cases)
        counts = Counter(row["expected"] for row in answers.values())
        if counts != dict.fromkeys(ACTIONS, size):
            raise ValueError(f"{part}: unbalanced actions")
        pairs = defaultdict(list)
        notes[part] = {}
        for key, case in cases.items():
            row = answers[key]
            if reference(case.state, Intent(row["intent"])) != (row["expected"], row["reason"]):
                raise ValueError(f"{key}: incorrect answer or reason")
            if families.setdefault(row["family"], part) != part:
                raise ValueError(f"{key}: note family crosses partitions")
            if row["pair_id"]:
                pairs[row["pair_id"]].append(key)
            notes[part][key] = re.sub(r"\W", "", unicodedata.normalize("NFKC", case.note))
        for pair, keys in pairs.items():
            if (len(keys) != 2 or len({(cases[k].state, cases[k].scores) for k in keys}) != 1
                    or len({notes[part][k] for k in keys}) != 2
                    or len({answers[k]["family"] for k in keys}) != 1
                    or len({answers[k]["expected"] for k in keys}) != 2):
                raise ValueError(f"{pair}: invalid contrast pair")
        summary[part] = dict(rows=len(cases), classes=dict(counts), pairs=sorted(pairs),
                             families=sorted(k for k, v in families.items() if v == part))
    if set(summary["dev"]["pairs"]).intersection(summary["holdout"]["pairs"]):
        raise ValueError("pair crosses partitions")
    max_ratio = max(SequenceMatcher(None, a, b).ratio() for a, b in
                    product(notes["dev"].values(), notes["holdout"].values()))
    if max_ratio >= NEAR:
        raise ValueError("near-duplicate notes cross partitions")
    return dict(splits=summary, near_threshold=NEAR, max_similarity=max_ratio)

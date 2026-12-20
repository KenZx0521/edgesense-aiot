import csv
import json
from collections import Counter

import numpy as np
import pytest

from models.experiment import LOCK, SPLIT, candidates, load_rows, metrics
from models.split import BLOCK, digest, group_ids, near_pairs
from replay.s2 import FIELDS


def test_frozen_groups():
    lock = json.loads(LOCK.read_text())
    assert digest(SPLIT) == lock["split_sha256"]
    with SPLIT.open() as file:
        rows = list(csv.DictReader(file))
    assert [int(row["cycle_id"]) for row in rows] == list(range(1, 2206))
    assert Counter(row["split"] for row in rows) == dict(train=1320, validation=450, test=435)
    for column in ("block", "group_id"):
        sets = {}
        for i, row in enumerate(rows):
            assert int(row["block"]) == i//BLOCK + 1
            assert sets.setdefault(row[column], row["split"]) == row["split"]
        assert len(sets) == 74
    assert {row["split"] for row in rows[:30]} == {"validation"}
    assert all(not split["missing_classes"] for split in lock["splits"].values())


def test_near_pairs_include_all_samples_and_merge_transitively():
    values = np.zeros((3, 60), dtype=np.float32)
    values[1, 1] = 0.00009
    values[2, 1] = 0.00018
    assert list(near_pairs({"a": values, "b": np.ones_like(values)})) == [(1, 2), (2, 3)]
    groups = group_ids(94, [(31, 61), (2, 33)])
    assert set(groups[:90]) == {1}
    assert set(groups[90:]) == {4}


def test_test_is_sealed():
    with pytest.raises(ValueError, match="sealed"):
        load_rows("test")


def test_model_inputs_and_seed():
    assert FIELDS == [f"{c}_{stat}" for c in ["PS1","PS2","EPS1","FS1","TS1","VS1"]
                      for stat in ["mean","std","min","max"]]
    for name, model in candidates():
        if name != "majority":
            assert model.random_state == 20261220


def test_absent_severe_class_has_no_recall():
    result = metrics(np.array([0, 1]), np.array([1, 1]), np.array([1, 0]))
    assert result["severe"]["recall"] is None
    assert result["matrix"] == [[0, 1, 0], [0, 1, 0], [0, 0, 0]]

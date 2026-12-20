import numpy as np
import pytest

from models.holdout import compare, eligible, report


def test_release_is_strict_on_f1_and_inclusive_on_recall():
    base = dict(macro_f1=.2)
    forest = dict(macro_f1=.3, severe=dict(recall=.85))
    assert eligible(True, base, forest)
    assert not eligible(False, base, forest)
    assert not eligible(True, base, forest | base)
    for recall in (None, .84999):
        assert not eligible(True, base, forest | dict(severe=dict(recall=recall)))


def test_stability_groups_and_missing_classes():
    data = report(np.array([1, 2, 2]), np.array([0, 2, 1]), np.array([0, 1, 1]))
    assert data["classes"] == [0, 1, 2]
    assert data["groups"]["0"]["severe"]["recall"] is None
    assert data["groups"]["1"]["severe"] == dict(hits=1, n=2, recall=.5)


def test_recompute_feature_limits():
    ref = np.array([[0., 100.]])
    assert compare(ref, np.array([[.0001, 100.009]]))["failed"] == 0
    assert compare(ref, np.array([[.00011, 100.011]]))["failed"] == 2
    with pytest.raises(ValueError):
        compare(ref, np.array([[0., np.nan]]))

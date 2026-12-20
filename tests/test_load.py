from collections import Counter

import pytest

from sim.load import plan, SIZES
from sim.report import compare, distribution, validate_plan


@pytest.mark.parametrize("n", SIZES)
def test_full_plan(n):
    entries = [dict(device_id=d, run_id=7, seq=seq, resend=int(dup)) for d, seq, dup in plan(n, 600)]
    expected, duplicates = validate_plan(entries, entries, n, 600, 7)
    assert len(expected) == 600 * n
    assert len(entries) == 600*n + (600 if n == 100 else 0)
    if n == 100:
        assert len(set(duplicates)) == 600
        assert set(Counter(d for d, _, _ in duplicates).values()) == {6}


def test_invalid_resend_rejected():
    row = dict(device_id="sim-001", run_id=7, seq=1, resend=1)
    with pytest.raises(ValueError, match="repeat marking"):
        validate_plan([row], [row], 1, 1, 7)


def test_missing_extra_and_duplicate_are_distinct():
    a, b, c = ("A", 1, 1), ("A", 1, 2), ("B", 1, 1)
    assert compare({a,b}, [a,a,c]) == dict(missing=[b], extra=[c], duplicates=[a])
    # Same row count can mask loss.
    assert compare({a,b}, [a,a]) == dict(missing=[b], extra=[], duplicates=[a])


def test_latency_summary():
    assert distribution([]) is None
    result = distribution(list(range(101)))
    assert result == dict(n=101, p50=50, p95=95, maximum=100)

from datetime import UTC, datetime, timedelta
from random import Random

import pytest

from backend.app.preprocessing import AcquisitionFilter, CausalMedian


def test_causal_median_matches_training_pandas_reference():
    pd = pytest.importorskip("pandas")
    random = Random(13)
    cases = [
        [None, 2, 2, 90, None, None, None, 4, 8, None, 2],
        [None, None, None],
        [0, None, 1, None, None, 3, 0, 4],
        [random.choice([None, None, 0, 1.25, 2, 85]) for _ in range(1000)],
    ]
    for values in cases:
        raw = pd.Series(values, dtype=float)
        filled = raw.ffill(limit=2)
        filtered = pd.Series(float("nan"), index=raw.index, dtype=float)
        segment = filled.isna().cumsum()
        for _, block in filled[filled.notna()].groupby(segment[filled.notna()]):
            filtered.loc[block.index] = block.rolling(3, min_periods=1).median()

        stream = CausalMedian()
        actual = [stream.push(value) for value in raw]
        pd.testing.assert_series_equal(pd.Series([p.filled for p in actual], dtype=float), filled)
        pd.testing.assert_series_equal(pd.Series([p.filtered for p in actual], dtype=float), filtered)
        assert [p.imputed for p in actual] == (raw.isna() & filled.notna()).tolist()


def test_irregular_acquisitions_use_only_past_slots_and_reset_after_gaps_and_restarts():
    start = datetime(2026, 12, 10, tzinfo=UTC)
    stream = AcquisitionFilter()

    def push(seconds, level, boot="one"):
        return stream.push(start + timedelta(seconds=seconds), level, boot)

    assert push(0.8, 2).filtered == 2
    assert push(0.95, 90).filtered is None  # A second acquisition in the same slot.
    assert push(1.05, 4).rate == 60
    assert push(3.6, 8).filtered == 4  # Internally forward-fill the missing second.
    fault = push(4.9, None)
    assert (fault.filtered, fault.imputed, fault.rate) == (8, True, None)
    assert push(5.05, None).filtered == 8
    assert push(6.0, None).filtered is None
    assert push(7.0, 3).filtered == 3
    after_gap = push(11.0, 9)
    assert after_gap.reset and after_gap.filtered == 9 and after_gap.rate is None
    reboot = push(12.0, 1, "two")
    assert reboot.reset and reboot.filtered == 1 and reboot.rate is None
    with pytest.raises(ValueError):
        push(10.0, 50, "two")

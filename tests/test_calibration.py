import numpy as np
import pandas as pd
import pytest

from kpibench import calibrate
from kpibench.run import calibration_row_share


def series(values, start="2013-01-01"):
    return pd.Series(values, index=pd.date_range(start, periods=len(values)))


@pytest.mark.parametrize("budget", [0.01, 0.02, 0.05, 0.10])
def test_threshold_respects_budget_and_is_tight(budget):
    scores = series(np.random.default_rng(1).gamma(2, 1, 365))
    threshold = calibrate.threshold_for_budget(scores, budget)
    assert (scores > threshold).mean() <= budget
    lower = scores[scores < threshold].max()
    assert (scores > lower).mean() > budget


def test_evaluation_days_are_rejected():
    with pytest.raises(ValueError):
        calibrate.threshold_for_budget(series([1.0, 2.0], "2013-12-31"), 0.02)
    with pytest.raises(ValueError):
        calibrate.row_share_threshold(series([1.0], "2014-06-01"), 0.02)


def test_row_share_threshold(sales, stores):
    share = calibration_row_share(sales, stores)
    assert share.index.max() <= pd.Timestamp("2013-12-31")
    assert calibrate.row_share_threshold(share, 0.02) == 1.0

"""Alarm thresholds. Input is calibration-period scores only, and that is enforced."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config


def check_calibration_only(index: pd.Index) -> None:
    dates = pd.DatetimeIndex(index)
    if dates.min() < pd.Timestamp(config.DATA_START) or \
            dates.max() > pd.Timestamp(config.CALIBRATION_END):
        raise ValueError("thresholds may only be calibrated on calibration-period days")


def threshold_for_budget(scores: pd.Series, budget: float) -> float:
    """Smallest observed score t such that at most `budget` of calibration days exceed t."""
    check_calibration_only(scores.index)
    values = np.sort(scores.fillna(0.0).to_numpy())
    allowed = int(np.floor(budget * len(values)))
    return float(values[len(values) - 1 - allowed])


def row_share_threshold(share: pd.Series, budget: float) -> float:
    """Highest minimum-row-share for which at most `budget` of calibration days fail the check."""
    check_calibration_only(share.index)
    values = np.sort(share.to_numpy())
    allowed = int(np.floor(budget * len(values)))
    return float(values[allowed])

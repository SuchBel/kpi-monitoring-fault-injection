"""Every fixed choice of the benchmark lives here."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
BUILD_DIR = ROOT / "build"
RESULTS_DIR = ROOT / "results"
DBT_DIR = ROOT / "dbt"

DATA_START = dt.date(2013, 1, 1)
CALIBRATION_END = dt.date(2013, 12, 31)          # first 12 months
EVAL_START = dt.date(2014, 1, 1)
EVAL_END = dt.date(2015, 7, 31)

# The public data has no rows for 180 stores from 2014-07-01 to 2014-12-31. That stretch (plus two
# weeks after the stores return) is a real gap: reported on its own, never counted as clean or decoy,
# and no fault is injected into it.
GAP_START = dt.date(2014, 7, 1)
GAP_END = dt.date(2015, 1, 14)

HORIZON_DAYS = 28                 # a fault counts as detected if caught within this many days
FA_BUDGETS = (0.01, 0.02, 0.05, 0.10)
PRIMARY_BUDGET = 0.02             # share of calibration days a calibrated layer may alarm on

TRAIN_WEEKS = 56
TRAIN_DAYS = TRAIN_WEEKS * 7      # Elementary's rolling training window (about one year)

L1_DEFAULT_MIN_SHARE = 0.90
L3_DEFAULT_Z = 3.5                # conventional robust z cut-off
ELEMENTARY_DEFAULT_SENSITIVITY = 3.0

LAYERS = ("L1_dbt_tests", "L2_elementary", "L3_context")
SETTINGS = ("calibrated", "default")
STORE_TYPES = ("a", "b", "c", "d")
ASSORTMENTS = ("a", "b", "c")


def date_range(start: dt.date, end: dt.date) -> list[dt.date]:
    """All days from start to end, both included."""
    return [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]

"""Replay: turn one dataset (clean or faulted) into day-level monitor output.

L3 is fed one day at a time. L1 (dbt tests) returns the dates on which each test fails, and L2
(Elementary) scores each day bucket only from that day and earlier ones; tests/test_no_leakage.py
checks all three against runs on data cut off at the day in question.
"""
from __future__ import annotations

import datetime as dt

import pandas as pd

from . import config
from .monitors import l1_dbt, l2_elementary
from .monitors.l3_context import ContextMonitor
from .warehouse import Warehouse, run_variables

SLICE_DAYS = config.TRAIN_DAYS


def replay_l3(monitor: ContextMonitor, visible: pd.DataFrame,
              days: list[pd.Timestamp]) -> pd.DataFrame:
    """One call per day; the monitor is handed that day's rows and nothing later."""
    window = visible[visible["Date"].isin(days)]
    records = []
    for date, rows in window.groupby("Date", sort=True):
        score, reason = monitor.score_day(rows)
        records.append(("L3_context", "calibrated", date, score, reason))
        records.append(("L3_context", "default", date, score, reason))
    return pd.DataFrame(records, columns=["layer", "setting", "date", "score", "reason"])


def warehouse_pass(warehouse: Warehouse, sales: pd.DataFrame, stores: pd.DataFrame,
                   run_end: dt.date, l1_share: float, train_weeks: int = config.TRAIN_WEEKS,
                   det_days: int = config.HORIZON_DAYS):
    """Load the rows before run_end, build the models and run the dbt and Elementary tests."""
    end = pd.Timestamp(run_end)
    rows = sales[(sales["Date"] < end) & (sales["Date"] >= end - pd.Timedelta(days=train_weeks * 7))]
    variables = run_variables(run_end, train_weeks, det_days, l1_share)
    warehouse.load(rows, stores)
    warehouse.build_models(variables)
    nodes = warehouse.test(["l1", "l2_configured", "l2_default"], variables)
    return l1_dbt.failing_dates(warehouse, nodes), l2_elementary.read_scores(warehouse)


def day_level(warehouse: Warehouse, monitor: ContextMonitor, sales: pd.DataFrame,
              stores: pd.DataFrame, run_end: dt.date, days: list[dt.date],
              l1_share: float) -> pd.DataFrame:
    """All three layers on the given days of one dataset."""
    wanted = [pd.Timestamp(d) for d in days]
    failing, anomaly = warehouse_pass(warehouse, sales, stores, run_end, l1_share)
    frames = []
    for setting, dates in failing.items():
        frames.append(pd.DataFrame({
            "layer": "L1_dbt_tests", "setting": setting, "date": wanted,
            "score": [1.0 if d in dates else 0.0 for d in wanted], "reason": ""}))
    for setting, scores in l2_elementary.daily_scores(anomaly).items():
        part = scores.reindex(pd.DatetimeIndex(wanted))
        frames.append(pd.DataFrame({
            "layer": "L2_elementary", "setting": setting, "date": wanted,
            "score": part["score"].fillna(0.0).to_numpy(),
            "reason": part["reason"].fillna("").to_numpy()}))
    frames.append(replay_l3(monitor, sales[sales["Date"] < pd.Timestamp(run_end)], wanted))
    return pd.concat(frames, ignore_index=True)

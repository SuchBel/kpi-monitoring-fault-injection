"""L2: read the anomaly scores Elementary computed (its per-test anomaly score tables). No scoring is redone here,
except for calibration days, where the full-year statistics Elementary reported are applied to the
metric values Elementary measured (see docs/design_decisions.md)."""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from ..warehouse import Warehouse

VARIANTS = {"calibrated": "l2_configured", "default": "l2_default"}


def read_scores(warehouse: Warehouse) -> pd.DataFrame:
    """One row per (test, series, day bucket), straight from Elementary's anomaly score tables."""
    tables = warehouse.query(
        "select table_name from information_schema.tables where table_schema = 'main_elementary' "
        "and table_name like '%!_!_anomaly!_scores!_!_tmp!_%' escape '!' order by table_name")
    parts = []
    for table in tables["table_name"]:
        test = re.match(r"test_[0-9a-f]+_(.+?)__anomaly_scores__tmp_", table).group(1)
        part = warehouse.query(
            "select column_name, dimension_value as segment, metric_name as metric, "
            "cast(bucket_start as date) as date, metric_value as value, anomaly_score as score, "
            f'training_avg as mean, training_stddev as std from main_elementary."{table}"')
        part.insert(0, "test", test)
        parts.append(part.rename(columns={"column_name": "column"}))
    if not parts:
        raise RuntimeError("Elementary produced no anomaly score tables")
    frame = pd.concat(parts, ignore_index=True)
    frame["date"] = pd.to_datetime(frame["date"])
    frame["variant"] = frame["test"].str.extract(r"^(l2_configured|l2_default)")
    for column in ("column", "segment"):
        frame[column] = frame[column].fillna("")
    return frame


def magnitude(metric: pd.Series, score: pd.Series) -> pd.Series:
    """Alarm strength: |z|, except freshness, where only a LATE update is a problem."""
    return pd.Series(np.where(metric == "freshness", score.clip(lower=0), score.abs()),
                     index=score.index).fillna(0.0)


def daily_scores(frame: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """{setting: DataFrame(date -> score, reason)} using each day's worst series."""
    out = {}
    for setting, variant in VARIANTS.items():
        part = frame[frame["variant"] == variant].copy()
        part["strength"] = magnitude(part["metric"], part["score"])
        worst = part.loc[part.groupby("date")["strength"].idxmax()]
        reason = (worst["test"].str.replace(variant + "_", "") + " " + worst["segment"]).str.strip()
        out[setting] = pd.DataFrame({"score": worst["strength"].to_numpy(),
                                     "reason": reason.to_numpy()},
                                    index=pd.DatetimeIndex(worst["date"])).sort_index()
    return out


def calibration_scores(frame: pd.DataFrame, calibration_end: pd.Timestamp) -> dict[str, pd.Series]:
    """Score each calibration day against the statistics of the whole calibration year.

    For each series (and weekday, for the seasonal variant) the last calibration bucket's
    training_avg / training_stddev cover every calibration day of that series.
    """
    out = {}
    cal = frame[frame["date"] <= calibration_end].copy()
    cal["weekday"] = np.where(cal["variant"] == "l2_configured", cal["date"].dt.dayofweek, -1)
    keys = ["test", "column", "segment", "metric", "weekday"]
    last = cal.sort_values("date").groupby(keys, dropna=False)[["mean", "std"]].last()
    joined = cal.drop(columns=["mean", "std"]).join(last, on=keys)
    z = (joined["value"] - joined["mean"]) / joined["std"].replace(0, np.nan)
    joined["strength"] = magnitude(joined["metric"], z.fillna(0.0))   # std 0 scores 0, as upstream
    for setting, variant in VARIANTS.items():
        out[setting] = joined[joined["variant"] == variant].groupby("date")["strength"].max()
    return out

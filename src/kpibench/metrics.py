"""Measured metrics from day-level monitor output. Pure functions, no I/O."""
from __future__ import annotations

import math

import pandas as pd

from . import config

Z95 = 1.959963984540054


def wilson(successes: int, n: int, z: float = Z95) -> tuple[float, float]:
    """95% Wilson score interval for a proportion."""
    if n == 0:
        return (math.nan, math.nan)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def alarms(daily: pd.DataFrame, thresholds: dict, budget: float) -> pd.Series:
    """Boolean alarm per row of day-level monitor output.

    daily: columns layer, setting, score. L1 scores are already 0/1 from the dbt tests.
    thresholds: {(layer, setting, budget): threshold}; default settings ignore the budget.
    """
    result = pd.Series(False, index=daily.index)
    for (layer, setting), part in daily.groupby(["layer", "setting"]):
        if layer == "L1_dbt_tests":
            result.loc[part.index] = part["score"] > 0.5
        else:
            key = (layer, setting, budget if setting == "calibrated" else None)
            result.loc[part.index] = part["score"] > thresholds[key]
    return result


def detect(fault_alarm_days: set, clean_alarm_days: set, start: pd.Timestamp,
           horizon: int = config.HORIZON_DAYS) -> dict:
    """Detection counts only alarms the fault caused: days that alarm with the fault and do not
    alarm on the same clean data. `raw` is any alarm at all inside the horizon."""
    end = start + pd.Timedelta(days=horizon)
    inside = {d for d in fault_alarm_days if start <= d < end}
    new = inside - clean_alarm_days
    return {"detected": bool(new), "ttd_days": (min(new) - start).days if new else math.nan,
            "raw_detected": bool(inside)}


def summarise_detections(rows: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    records = []
    for key, part in rows.groupby(by, sort=True):
        n, k = len(part), int(part["detected"].sum())
        low, high = wilson(k, n)
        ttd = part.loc[part["detected"], "ttd_days"]
        record = dict(zip(by, key if isinstance(key, tuple) else (key,)))
        record.update(n=n, detected=k, missed=n - k, detection_rate=k / n, ci_low=low, ci_high=high,
                      ttd_median=ttd.median() if k else math.nan,
                      ttd_q25=ttd.quantile(0.25) if k else math.nan,
                      ttd_q75=ttd.quantile(0.75) if k else math.nan,
                      raw_alarm_rate=part["raw_detected"].mean())
        records.append(record)
    return pd.DataFrame(records)


def false_alarm_rates(clean: pd.DataFrame, decoys: pd.DataFrame,
                      decoy_types: list[str]) -> pd.DataFrame:
    """clean: day-level output of the clean replay with an `alarm` column (evaluation days)."""
    merged = clean.join(decoys, on="date")
    records = []
    for (layer, setting), part in merged.groupby(["layer", "setting"]):
        groups = [(c, part[part["day_class"] == c]) for c in ("clean", "decoy", "known_gap")]
        groups += [(f"decoy:{t}", part[part[t] & (part["day_class"] == "decoy")])
                   for t in decoy_types]
        for name, days in groups:
            n, k = len(days), int(days["alarm"].sum())
            low, high = wilson(k, n)
            records.append({"layer": layer, "setting": setting, "day_group": name, "days": n,
                            "alarm_days": k, "false_alarm_rate": k / n if n else math.nan,
                            "ci_low": low, "ci_high": high})
    return pd.DataFrame(records)

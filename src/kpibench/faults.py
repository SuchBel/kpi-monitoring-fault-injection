"""Fault injector: returns a corrupted COPY of the sales rows plus a ground-truth label.

A seed fixes the fault start date, the affected segment and the order in which stores are picked,
so every magnitude of a scenario hits the same place at the same time (paired comparison).
"""
from __future__ import annotations

import datetime as dt
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from . import config

SCENARIOS: dict[str, tuple] = {
    "A_segment_inflation": (0.05, 0.10, 0.25, 0.50, 1.00),
    "B_definition_change": (0.05, 0.10, 0.25, 0.50, 1.00),
    # (window length in days, share of stores)
    "C_duplicate_window": tuple((d, s) for d in (7, 14, 30) for s in (0.10, 0.30, 1.00)),
    "D_silent_drop": (0.05, 0.20, 0.50),
    "E_stale_segment": (1.0,),
}
SEGMENTS = [("StoreType", v) for v in config.STORE_TYPES] + \
           [("Assortment", v) for v in config.ASSORTMENTS]


def magnitude_label(scenario: str, magnitude) -> str:
    if scenario == "C_duplicate_window":
        return f"{magnitude[0]}d_{int(magnitude[1] * 100)}pct"
    if scenario == "E_stale_segment":
        return "freeze"
    return f"{int(round(magnitude * 100))}pct"


@dataclass(frozen=True)
class Label:
    scenario: str
    magnitude: str
    seed: int
    start_date: dt.date
    end_date: dt.date
    segment: str
    n_stores: int
    n_rows_changed: int

    def as_dict(self) -> dict:
        return asdict(self)


def eligible_start_dates(horizon: int = config.HORIZON_DAYS) -> list[dt.date]:
    """Evaluation days whose whole detection horizon avoids the real data gap."""
    span = dt.timedelta(days=horizon - 1)
    return [d for d in config.date_range(config.EVAL_START, config.EVAL_END - span)
            if d + span < config.GAP_START or d > config.GAP_END]


def seed_plan(seed: int) -> dict:
    rng = np.random.default_rng([20240101, seed])
    days = eligible_start_dates()
    return {
        "start": days[int(rng.integers(len(days)))],
        "segment": SEGMENTS[int(rng.integers(len(SEGMENTS)))],
    }


def store_order(stores: pd.DataFrame, seed: int) -> np.ndarray:
    """The order in which this seed picks stores: a bigger share always contains a smaller one."""
    rng = np.random.default_rng([20240101, seed, 1])
    return rng.permutation(np.sort(stores["Store"].to_numpy()))


def calibration_ticket(sales: pd.DataFrame) -> float:
    """Average revenue per customer, from calibration data only."""
    cal = sales[sales["Date"] <= pd.Timestamp(config.CALIBRATION_END)]
    return float(cal["Sales"].sum() / cal["Customers"].sum())


def inject(sales: pd.DataFrame, stores: pd.DataFrame, scenario: str, magnitude, seed: int,
           ticket: float) -> tuple[pd.DataFrame, Label]:
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario {scenario}")
    plan = seed_plan(seed)
    start = plan["start"]
    start_ts = pd.Timestamp(start)
    last = sales["Date"].max()
    out = sales.copy()

    column, value = plan["segment"]
    seg_stores = stores.loc[stores[column] == value, "Store"].to_numpy()
    segment = f"{column}={value}"
    end = last.date()

    if scenario in ("A_segment_inflation", "B_definition_change"):
        rows = (out["Date"] >= start_ts) & out["Store"].isin(seg_stores) & (out["Sales"] > 0)
        if scenario == "A_segment_inflation":
            new = out.loc[rows, "Sales"] * (1 + magnitude)
        else:   # "Sales" silently starts to include a share of customer-based revenue
            new = out.loc[rows, "Sales"] + magnitude * ticket * out.loc[rows, "Customers"]
        out.loc[rows, "Sales"] = new.round().astype("int64")
        n_stores, n_rows = len(seg_stores), int(rows.sum())

    elif scenario == "C_duplicate_window":
        length, share = magnitude
        picked = store_order(stores, seed)[: int(round(share * len(stores)))]
        stop = start_ts + pd.Timedelta(days=length - 1)
        rows = out["Date"].between(start_ts, stop) & out["Store"].isin(picked)
        out = pd.concat([out, out[rows]], ignore_index=True)
        out = out.sort_values(["Date", "Store"], kind="stable").reset_index(drop=True)
        segment = f"random {int(share * 100)}% of stores"
        end = stop.date()
        n_stores, n_rows = len(picked), int(rows.sum())

    elif scenario == "D_silent_drop":
        picked = store_order(stores, seed)[: int(round(magnitude * len(stores)))]
        rows = (out["Date"] >= start_ts) & out["Store"].isin(picked)
        out = out[~rows].reset_index(drop=True)
        segment = f"random {int(magnitude * 100)}% of stores"
        n_stores, n_rows = len(picked), int(rows.sum())

    else:   # E_stale_segment: each store repeats its last good (open, non-zero) day
        good = sales[(sales["Date"] < start_ts) & sales["Store"].isin(seg_stores)
                     & (sales["Sales"] > 0)]
        frozen = good.sort_values("Date").groupby("Store")[["Sales", "Customers"]].last()
        rows = (out["Date"] >= start_ts) & out["Store"].isin(frozen.index)
        for col in ("Sales", "Customers"):
            out.loc[rows, col] = out.loc[rows, "Store"].map(frozen[col]).astype("int64")
        n_stores, n_rows = len(frozen), int(rows.sum())

    label = Label(scenario, magnitude_label(scenario, magnitude), seed, start, end, segment,
                  int(n_stores), n_rows)
    return out, label

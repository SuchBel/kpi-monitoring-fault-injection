"""L3: a small, explainable context-aware KPI monitor.

Every store is compared with its own usual value for this kind of day (weekday, promo, school and
state holiday), learned from calibration data. A segment's score is the largest of four checks,
each in robust z units (median / MAD of the same quantity on calibration days of the same day type):

  level      actual / expected sales of the segment's open stores
  relative   the segment's level compared with all other stores on the same day
  ticket     sales per customer compared with expected sales per customer
  stores     reconciliation: rows reported by the segment equal its number of stores
"""
from __future__ import annotations

import numpy as np
import pandas as pd

KEYS = [["Store", "DayOfWeek", "Promo", "SchoolHoliday", "Holiday"],
        ["Store", "DayOfWeek", "Promo"],
        ["Store", "Promo"],
        ["Store"]]
MISMATCH_SCORE = 100.0       # a failed reconciliation is not a matter of degree
MAD_FLOOR = 0.01             # about a 1% move; stops a near-constant series exploding


def _prepare(sales: pd.DataFrame) -> pd.DataFrame:
    out = sales[["Store", "DayOfWeek", "Date", "Sales", "Customers", "Open", "Promo",
                 "SchoolHoliday"]].copy()
    out["Holiday"] = (sales["StateHoliday"] != "0").astype("int8")
    return out


class ContextMonitor:
    def __init__(self, stores: pd.DataFrame):
        ids = stores["Store"].to_numpy()
        self.series: dict[str, np.ndarray] = {"all": ids}
        for column in ("StoreType", "Assortment"):
            for value in sorted(stores[column].unique()):
                self.series[f"{column}={value}"] = stores.loc[stores[column] == value,
                                                              "Store"].to_numpy()
        size = int(ids.max()) + 1
        self.masks = {}
        for name, members in self.series.items():
            mask = np.zeros(size, dtype=bool)
            mask[members] = True
            self.masks[name] = mask
        self.baselines: list[pd.DataFrame] = []
        self.norms: dict[tuple, tuple[float, float]] = {}

    # ---- fitting (calibration data only) ---------------------------------------------------
    def _baselines(self, train: pd.DataFrame) -> list[pd.DataFrame]:
        trading = train[(train["Open"] == 1) & (train["Sales"] > 0)]
        return [trading.groupby(keys)[["Sales", "Customers"]].median()
                .rename(columns={"Sales": "exp_sales", "Customers": "exp_customers"})
                for keys in KEYS]

    @staticmethod
    def _expected(day: pd.DataFrame, baselines: list[pd.DataFrame]) -> pd.DataFrame:
        out = day.join(baselines[0], on=KEYS[0])
        for keys, table in zip(KEYS[1:], baselines[1:]):
            missing = out["exp_sales"].isna()
            if not missing.any():
                break
            fill = out.loc[missing, keys].join(table, on=keys)
            out.loc[missing, ["exp_sales", "exp_customers"]] = fill[["exp_sales",
                                                                    "exp_customers"]].values
        return out

    @staticmethod
    def day_type(day: pd.DataFrame) -> str:
        if (day["Holiday"] == 1).any():
            return "holiday"
        if int(day["DayOfWeek"].iloc[0]) == 7:
            return "sunday"
        return "promo" if day["Promo"].mean() > 0.5 else "regular"

    def _measures(self, day: pd.DataFrame, baselines: list[pd.DataFrame]) -> dict:
        """Raw log-ratios per (series, check) for one day of rows."""
        frame = self._expected(day, baselines)
        store = frame["Store"].to_numpy()
        trading = ((frame["Open"] == 1) & (frame["Sales"] > 0)
                   & frame["exp_sales"].notna()).to_numpy()
        values = np.nan_to_num(frame[["Sales", "Customers", "exp_sales",
                                      "exp_customers"]].to_numpy(dtype=float))[trading]
        open_store = store[trading]
        total = values.sum(axis=0)
        out: dict = {}
        for name, mask in self.masks.items():
            inside = mask[open_store]
            part = values[inside].sum(axis=0)
            if part[2] > 0 and part[0] > 0:
                level = np.log(part[0] / part[2])
                out[(name, "level")] = level
                if part[1] > 0 and part[3] > 0:
                    out[(name, "ticket")] = np.log((part[0] / part[1]) / (part[2] / part[3]))
                rest = total - part
                if name != "all" and rest[0] > 0 and rest[2] > 0:
                    out[(name, "relative")] = level - np.log(rest[0] / rest[2])
        return out

    def _mismatches(self, day: pd.DataFrame) -> list[str]:
        store = day["Store"].to_numpy()
        return [name for name, mask in self.masks.items()
                if int(mask[store].sum()) != len(self.series[name])]

    def fit(self, calibration: pd.DataFrame) -> pd.Series:
        """Learn baselines and return out-of-sample scores for the calibration days.

        Each calibration month is scored with baselines learned from the other months, so the
        calibration scores (which set the alarm threshold) are not flattered by in-sample fit.
        """
        cal = _prepare(calibration)
        month = cal["Date"].dt.to_period("M")
        raw: dict[pd.Timestamp, tuple[str, dict, list]] = {}
        for period in month.unique():
            baselines = self._baselines(cal[month != period])
            for date, day in cal[month == period].groupby("Date", sort=True):
                raw[date] = (self.day_type(day), self._measures(day, baselines),
                             self._mismatches(day))
        pooled: dict[tuple, list] = {}
        for day_type, measures, _ in raw.values():
            for (name, check), value in measures.items():
                pooled.setdefault((name, check, day_type), []).append(value)
                pooled.setdefault((name, check, "any"), []).append(value)
        for key, values in pooled.items():
            if len(values) >= 5:
                array = np.asarray(values)
                median = float(np.median(array))
                mad = float(np.median(np.abs(array - median))) * 1.4826
                self.norms[key] = (median, max(mad, MAD_FLOOR))
        self.baselines = self._baselines(cal)
        return pd.Series({date: self._score(*item)[0] for date, item in sorted(raw.items())})

    # ---- scoring -----------------------------------------------------------------------------
    def _score(self, day_type: str, measures: dict, mismatches: list[str]) -> tuple[float, str]:
        best, reason = 0.0, ""
        for (name, check), value in measures.items():
            norm = self.norms.get((name, check, day_type)) or self.norms.get((name, check, "any"))
            if norm is None:
                continue
            z = abs(value - norm[0]) / norm[1]
            if z > best:
                best, reason = float(z), f"{check} {name}"
        if mismatches:
            best, reason = MISMATCH_SCORE, f"stores {mismatches[0]}"
        return best, reason

    def score_day(self, day_rows: pd.DataFrame) -> tuple[float, str]:
        """Score one day. The only inputs are that day's rows and what was fitted."""
        if not self.baselines:
            raise RuntimeError("call fit() first")
        if day_rows["Date"].nunique() != 1:
            raise ValueError("score_day takes the rows of exactly one day")
        day = _prepare(day_rows)
        return self._score(self.day_type(day), self._measures(day, self.baselines),
                           self._mismatches(day))

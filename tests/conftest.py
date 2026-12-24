"""Tiny hand-made frames for unit tests. They are NOT the benchmark data and produce no results."""
import numpy as np
import pandas as pd
import pytest


@pytest.fixture(scope="session")
def stores():
    n = 40
    return pd.DataFrame({
        "Store": np.arange(1, n + 1),
        "StoreType": [("a", "b", "c", "d")[i % 4] for i in range(n)],
        "Assortment": [("a", "b", "c")[i % 3] for i in range(n)],
    })


@pytest.fixture(scope="session")
def sales(stores):
    dates = pd.date_range("2013-01-01", "2015-07-31")
    rng = np.random.default_rng(0)
    frame = pd.DataFrame({
        "Store": np.tile(stores["Store"].to_numpy(), len(dates)),
        "Date": np.repeat(dates.to_numpy(), len(stores)),
    })
    frame["DayOfWeek"] = frame["Date"].dt.dayofweek + 1
    frame["Open"] = (frame["DayOfWeek"] != 7).astype(int)
    week = (frame["Date"] - pd.Timestamp("2012-12-31")).dt.days // 7
    frame["Promo"] = ((week % 2 == 0) & (frame["DayOfWeek"] <= 5)).astype(int)
    base = 1000 + 50 * frame["Store"] + 300 * frame["Promo"]
    frame["Sales"] = (base * rng.normal(1, 0.03, len(frame))).round().astype(int) * frame["Open"]
    frame["Customers"] = (frame["Sales"] / 9).round().astype(int)
    frame["StateHoliday"] = "0"
    frame["SchoolHoliday"] = 0
    return frame[["Store", "DayOfWeek", "Date", "Sales", "Customers", "Open", "Promo",
                  "StateHoliday", "SchoolHoliday"]]

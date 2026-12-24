"""Load and verify the Rossmann files. Nothing is ever substituted if they are missing."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import config

SALES_COLUMNS = ["Store", "DayOfWeek", "Date", "Sales", "Customers", "Open", "Promo",
                 "StateHoliday", "SchoolHoliday"]
STORE_COLUMNS = ["Store", "StoreType", "Assortment", "CompetitionDistance",
                 "CompetitionOpenSinceMonth", "CompetitionOpenSinceYear", "Promo2",
                 "Promo2SinceWeek", "Promo2SinceYear", "PromoInterval"]


class DatasetError(RuntimeError):
    pass


def _read(path: Path, expected: list[str], **kwargs) -> pd.DataFrame:
    if not path.exists():
        raise DatasetError(
            f"{path.name} not found in {path.parent}. Download the Rossmann Store Sales data from "
            "https://www.kaggle.com/competitions/rossmann-store-sales/data and put it there.")
    frame = pd.read_csv(path, **kwargs)
    if list(frame.columns) != expected:
        raise DatasetError(f"{path.name}: unexpected columns {list(frame.columns)}")
    return frame


def load_sales(raw_dir: Path = config.RAW_DIR) -> pd.DataFrame:
    frame = _read(raw_dir / "train.csv", SALES_COLUMNS, dtype={"StateHoliday": str},
                  parse_dates=["Date"])
    return frame.sort_values(["Date", "Store"], kind="stable").reset_index(drop=True)


def load_stores(raw_dir: Path = config.RAW_DIR) -> pd.DataFrame:
    return _read(raw_dir / "store.csv", STORE_COLUMNS)

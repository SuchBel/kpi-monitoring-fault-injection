"""L1: ordinary dbt tests. Returns the dates on which the daily dbt run would have gone red."""
from __future__ import annotations

import pandas as pd

from ..warehouse import Warehouse

DATED_TESTS = ["l1_unique_store_day", "l1_freshness",
               "l1_row_count_default", "l1_row_count_calibrated"]


def failing_dates(warehouse: Warehouse, nodes) -> dict[str, set]:
    """{setting: set of failing dates}. Generic tests have no date and must simply pass."""
    undated = [n.node.name for n in nodes
               if "l1" in n.node.config.tags and str(n.status) != "pass"
               and n.node.name not in DATED_TESTS]
    if undated:   # no injected fault should cause this; stop rather than guess a date
        raise RuntimeError(f"unexpected generic test failure: {undated}")
    dates = {}
    for name in DATED_TESTS:
        frame = warehouse.query(f"select sales_date from main_dbt_test__audit.{name}")
        dates[name] = set(pd.to_datetime(frame["sales_date"]))
    shared = dates["l1_unique_store_day"] | dates["l1_freshness"]
    return {"default": shared | dates["l1_row_count_default"],
            "calibrated": shared | dates["l1_row_count_calibrated"]}

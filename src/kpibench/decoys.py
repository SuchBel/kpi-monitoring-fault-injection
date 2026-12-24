"""Days that look odd but are normal. Built from the dataset's own flags, never from faults."""
from __future__ import annotations

import pandas as pd

from . import config

DECOY_TYPES = ["sunday", "state_holiday", "school_holiday", "store_closures", "promo_start",
               "promo_end", "christmas_new_year"]


def decoy_table(sales: pd.DataFrame) -> pd.DataFrame:
    """One row per calendar day with a boolean per decoy type and a day_class."""
    daily = pd.DataFrame({
        "state_holiday_share": (sales["StateHoliday"] != "0").groupby(sales["Date"]).mean(),
        "school_holiday_share": sales.groupby("Date")["SchoolHoliday"].mean(),
        "closed_share": 1 - sales.groupby("Date")["Open"].mean(),
        "promo": sales.groupby("Date")["Promo"].mean() > 0.5,
    }).sort_index()
    out = pd.DataFrame(index=daily.index)
    out["sunday"] = out.index.dayofweek == 6
    out["state_holiday"] = daily["state_holiday_share"] > 0
    out["school_holiday"] = daily["school_holiday_share"] > 0.5
    out["store_closures"] = daily["closed_share"] > 0.5
    # A promo "start" is the first promo day of a block; its "end" is the first day after the block.
    # Sundays are never promo days, so compare with the previous non-Sunday.
    weekdays = daily.loc[daily.index.dayofweek != 6, "promo"]
    week = weekdays.index.to_period("W")
    block = weekdays.groupby(week).transform("max")
    previous_block = block.shift(1, fill_value=block.iloc[0])
    first_of_week = ~pd.Series(week, index=weekdays.index).duplicated()
    out["promo_start"] = (first_of_week & block.astype(bool) & ~previous_block.astype(bool)) \
        .reindex(out.index, fill_value=False)
    out["promo_end"] = (first_of_week & ~block.astype(bool) & previous_block.astype(bool)) \
        .reindex(out.index, fill_value=False)
    md = out.index.month * 100 + out.index.day
    out["christmas_new_year"] = (md >= 1215) | (md <= 106)
    out = out.astype(bool)
    in_gap = (out.index >= pd.Timestamp(config.GAP_START)) & \
             (out.index <= pd.Timestamp(config.GAP_END))
    out["day_class"] = "clean"
    out.loc[out[DECOY_TYPES].any(axis=1), "day_class"] = "decoy"
    out.loc[in_gap, "day_class"] = "known_gap"
    out.index.name = "date"
    return out

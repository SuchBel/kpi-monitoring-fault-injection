import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from kpibench import config, faults

TICKET = 9.0
SEEDS = [0, 1, 2]


def keyed(frame):
    return frame.set_index(["Date", "Store"]).sort_index()


def segment_ids(stores, label):
    column, value = label.segment.split("=")
    return set(stores.loc[stores[column] == value, "Store"])


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("scenario", ["A_segment_inflation", "B_definition_change"])
def test_value_faults_change_exactly_the_labelled_rows(sales, stores, scenario, seed):
    before = sales.copy()
    out, label = faults.inject(sales, stores, scenario, 0.25, seed, TICKET)
    assert_frame_equal(sales, before)                     # the input is never modified
    a, b = keyed(sales), keyed(out)
    changed = a["Sales"] != b["Sales"]
    dates, ids = changed[changed].index.get_level_values(0), \
        set(changed[changed].index.get_level_values(1))
    assert int(changed.sum()) == label.n_rows_changed > 0
    assert dates.min() >= pd.Timestamp(label.start_date)
    assert ids <= segment_ids(stores, label)
    old = a.loc[changed, "Sales"]
    add = old * 0.25 if scenario == "A_segment_inflation" else \
        0.25 * TICKET * a.loc[changed, "Customers"]
    np.testing.assert_array_equal(b.loc[changed, "Sales"], (old + add).round().astype(int))
    assert_frame_equal(a.drop(columns="Sales"), b.drop(columns="Sales"))


@pytest.mark.parametrize("seed", SEEDS)
def test_duplicate_window(sales, stores, seed):
    out, label = faults.inject(sales, stores, "C_duplicate_window", (7, 0.30), seed, TICKET)
    extra = out[out.duplicated(["Store", "Date"])]
    assert len(out) - len(sales) == len(extra) == label.n_rows_changed == 7 * label.n_stores
    assert label.n_stores == 12
    assert extra["Date"].min() == pd.Timestamp(label.start_date)
    assert extra["Date"].max() == pd.Timestamp(label.end_date)
    assert_frame_equal(keyed(out[~out.duplicated(["Store", "Date"])]), keyed(sales))


@pytest.mark.parametrize("seed", SEEDS)
def test_silent_drop_removes_rows_only(sales, stores, seed):
    out, label = faults.inject(sales, stores, "D_silent_drop", 0.20, seed, TICKET)
    gone = keyed(sales).index.difference(keyed(out).index)
    assert len(gone) == label.n_rows_changed > 0
    assert len(set(gone.get_level_values(1))) == label.n_stores == 8
    assert gone.get_level_values(0).min() == pd.Timestamp(label.start_date)
    assert not out.isna().any().any()
    assert_frame_equal(keyed(out), keyed(sales).loc[keyed(out).index])


@pytest.mark.parametrize("seed", SEEDS)
def test_stale_segment_repeats_last_good_day(sales, stores, seed):
    out, label = faults.inject(sales, stores, "E_stale_segment", 1.0, seed, TICKET)
    start = pd.Timestamp(label.start_date)
    ids = segment_ids(stores, label)
    good = sales[(sales["Date"] < start) & (sales["Sales"] > 0)].sort_values("Date") \
        .groupby("Store")[["Sales", "Customers"]].last()
    after = out[(out["Date"] >= start) & out["Store"].isin(ids)]
    assert len(after) == label.n_rows_changed
    for column in ("Sales", "Customers"):
        np.testing.assert_array_equal(after[column], after["Store"].map(good[column]))
    untouched = ~((sales["Date"] >= start) & sales["Store"].isin(ids))
    assert_frame_equal(out[untouched], sales[untouched])


def test_seed_fixes_place_and_time_across_magnitudes(sales, stores):
    labels = [faults.inject(sales, stores, "A_segment_inflation", m, 4, TICKET)[1]
              for m in (0.05, 1.0)]
    assert labels[0].start_date == labels[1].start_date
    assert labels[0].segment == labels[1].segment


def test_start_dates_avoid_calibration_and_the_real_gap():
    for start in faults.eligible_start_dates():
        end = start + pd.Timedelta(days=config.HORIZON_DAYS - 1)
        assert start >= config.EVAL_START and end <= config.EVAL_END
        assert end < config.GAP_START or start > config.GAP_END

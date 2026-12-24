import datetime as dt

import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal, assert_series_equal

from kpibench import config, data
from kpibench.replay import replay_l3, warehouse_pass
from kpibench.run import fit_context_monitor

DAYS = list(pd.date_range("2014-03-03", "2014-03-16"))
CUT = pd.Timestamp("2014-03-09")


def scramble(frame, after):
    out = frame.copy()
    later = out["Date"] > after
    out.loc[later, "Sales"] = out.loc[later, "Sales"] * 7 + 1
    return out


def test_l3_earlier_scores_ignore_later_data(sales, stores):
    monitor, _ = fit_context_monitor(sales, stores)
    full = replay_l3(monitor, sales, DAYS)
    cut = replay_l3(monitor, sales[sales["Date"] <= CUT], DAYS)
    wild = replay_l3(monitor, scramble(sales, CUT), DAYS)
    early = lambda f: f[f["date"] <= CUT].reset_index(drop=True)
    assert_frame_equal(early(full), early(cut))
    assert_frame_equal(early(full), early(wild))
    assert not full.equals(wild)          # the later days really were changed


def test_l3_fit_uses_calibration_only(sales, stores):
    _, scores = fit_context_monitor(sales, stores)
    _, again = fit_context_monitor(scramble(sales, pd.Timestamp(config.CALIBRATION_END)), stores)
    assert_series_equal(scores, again)


def test_l3_refuses_more_than_one_day(sales, stores):
    monitor, _ = fit_context_monitor(sales, stores)
    with pytest.raises(ValueError):
        monitor.score_day(sales[sales["Date"].isin(DAYS[:2])])


@pytest.mark.integration
def test_dbt_and_elementary_do_not_see_the_future():
    """Real dbt + Elementary run twice: once with later days present, once with them removed."""
    if not (config.RAW_DIR / "train.csv").exists() or \
            not (config.DBT_DIR / "dbt_packages" / "elementary").exists():
        pytest.skip("needs the dataset and dbt packages (run setup.ps1)")
    from kpibench.warehouse import Warehouse

    sales, stores = data.load_sales(), data.load_stores()
    warehouse = Warehouse(config.BUILD_DIR / "work" / "test")    # short path for Windows
    warehouse.build_template()
    end = dt.date(2014, 3, 31)
    cut = pd.Timestamp("2014-03-14")
    # a duplicate AFTER the cut: the run without it must score the earlier days identically
    extra = sales[sales["Date"] == pd.Timestamp("2014-03-20")]
    with_future = pd.concat([sales, extra], ignore_index=True)
    failing_full, full = warehouse_pass(warehouse, with_future, stores, end, 1.0)
    failing_cut, short = warehouse_pass(warehouse, sales[sales["Date"] <= cut], stores, end, 1.0)

    for setting in config.SETTINGS:
        assert {d for d in failing_full[setting] if d <= cut} == \
            {d for d in failing_cut[setting] if d <= cut}
    keys = ["test", "column", "segment", "metric", "date"]
    a = full[full["date"] <= cut].set_index(keys)["score"].sort_index()
    b = short[short["date"] <= cut].set_index(keys)["score"].sort_index()
    assert len(a) > 1000
    assert a.index.equals(b.index)
    np.testing.assert_allclose(a.to_numpy(float), b.to_numpy(float), rtol=1e-4, atol=1e-4)

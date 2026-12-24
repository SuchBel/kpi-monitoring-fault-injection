import math

import pandas as pd
import pytest

from kpibench import metrics

DAY = pd.Timestamp("2014-03-01")


def days(*offsets):
    return {DAY + pd.Timedelta(days=o) for o in offsets}


def test_wilson_known_values():
    assert metrics.wilson(5, 10) == pytest.approx((0.2366, 0.7634), abs=1e-4)
    assert metrics.wilson(0, 10) == pytest.approx((0.0, 0.2775), abs=1e-4)
    assert metrics.wilson(10, 10) == pytest.approx((0.7225, 1.0), abs=1e-4)


def test_detection_ignores_alarms_present_without_the_fault():
    found = metrics.detect(days(0, 3, 5), days(0, 3), DAY, horizon=28)
    assert found == {"detected": True, "ttd_days": 5, "raw_detected": True}
    missed = metrics.detect(days(0), days(0), DAY, horizon=28)
    assert not missed["detected"] and missed["raw_detected"] and math.isnan(missed["ttd_days"])


def test_detection_horizon_bounds():
    assert metrics.detect(days(27), set(), DAY, horizon=28)["ttd_days"] == 27
    assert not metrics.detect(days(28, -1), set(), DAY, horizon=28)["detected"]


def test_summary_counts_misses_and_quartiles():
    rows = pd.DataFrame({"layer": "x", "detected": [True, True, True, False],
                         "ttd_days": [0, 2, 4, math.nan], "raw_detected": True})
    s = metrics.summarise_detections(rows, ["layer"]).iloc[0]
    assert (s["n"], s["detected"], s["missed"]) == (4, 3, 1)
    assert (s["ttd_median"], s["ttd_q25"], s["ttd_q75"]) == (2, 1, 3)


def test_thresholds_apply_per_layer_and_setting():
    daily = pd.DataFrame({"layer": ["L1_dbt_tests", "L2_elementary", "L2_elementary"],
                          "setting": ["default", "default", "calibrated"],
                          "score": [1.0, 3.5, 3.5]})
    thresholds = {("L2_elementary", "default", None): 3.0,
                  ("L2_elementary", "calibrated", 0.02): 4.0}
    assert list(metrics.alarms(daily, thresholds, 0.02)) == [True, True, False]


def test_false_alarm_rates_split_clean_decoy_and_gap():
    dates = pd.date_range(DAY, periods=4)
    clean = pd.DataFrame({"layer": "x", "setting": "default", "date": dates,
                          "alarm": [True, False, True, True]})
    decoy = pd.DataFrame({"day_class": ["clean", "clean", "decoy", "known_gap"],
                          "sunday": [False, False, True, False]}, index=dates)
    out = metrics.false_alarm_rates(clean, decoy, ["sunday"]).set_index("day_group")
    assert out.loc["clean", "false_alarm_rate"] == 0.5
    assert out.loc["decoy", "false_alarm_rate"] == 1.0
    assert out.loc["known_gap", "days"] == 1
    assert out.loc["decoy:sunday", "alarm_days"] == 1

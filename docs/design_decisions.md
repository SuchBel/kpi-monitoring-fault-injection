# Design decisions

## Periods
Calibration is 2013. Evaluation is 2014-01-01 to 2015-07-31. Every threshold comes from calibration
days with no faults; `calibrate.py` raises an error if given any other date.

## The real data gap
2014-07-01 to 2015-01-14 (the gap plus two weeks) is its own day group, "known_gap". Fault start
dates are drawn so that no detection window touches it.

## L1 dbt tests
Built-in not_null, unique, accepted_values and relationships tests on the sources; singular tests for
one row per store per day, no missing calendar day, and a minimum share of stores reporting. The
default share is 90%. The calibrated share is the strictest one that stays inside the false-alarm
budget on 2013, which here is every store. The tests return the failing dates, so one `dbt test`
gives the same days a daily run would.

## L2 Elementary
- Package and CLI 0.26.1, dbt-core 1.11, dbt-duckdb 1.11.1.
- **Training window:** 56 weeks (392 days) ending at the run date, about the length of the
  calibration period. As in normal Elementary use, the window includes the day being scored.
- **configured** (used for "calibrated"): day_of_week seasonality; column tests on open stores only,
  split by `is_promo`, so Elementary has weekday and promo context.
- **default**: no seasonality, no filter, no promo split, sensitivity 3. The training window is still
  one year, not the package's 14 days.
- Tests: volume, freshness, dimension (StoreType, Assortment), column average of `sales` on the fact
  and of `total_sales` and `sales_per_customer` on the KPI mart.
- A day's score is the largest |z| over all series (freshness: late updates only).
- **One run per dataset, not per day.** Elementary scores each day bucket from that bucket and the
  ones before it, so one run over a slice gives the day-level scores for the whole slice. Each
  faulted dataset is run with the window ending 28 days after the fault start, so on the first fault
  day the history is 365 days and on the last it is 392. `tests/test_no_leakage.py` removes the later
  days and checks the earlier scores do not change.
- **Calibration days** are scored against the statistics of all of 2013 for each series and weekday,
  which Elementary reports on the last 2013 bucket. This is the one place where the z-score is
  computed by this project (from Elementary's own metric values and statistics).
- **Speed settings:** Elementary's run and artifact logging is switched off and the harness reads
  the per-test anomaly score tables. Scoring is unchanged. The dbt connection is closed after each
  command (`keep_open: false`) and every run starts from a copy of an empty template database, so
  no history carries between datasets.

## L3 context monitor
For each store and kind of day (weekday, promo, school holiday, state holiday) the expected sales and
customers are 2013 medians. Per chain, StoreType and Assortment it scores four things in robust z
units: actual against expected, the same relative to all other stores, sales per customer against
expected, and whether the segment reports exactly its number of stores. Calibration scores are
leave-one-month-out. Default cut-off: 3.5.

## Detection
A fault is detected by a layer if, within 28 days of its start, there is an alarm on a day that does
not alarm in the clean run with the same window. Without this rule a Christmas false alarm would
count as a detection. `detections.csv` also has `raw_detected` (any alarm at all).

## Seeds
A seed fixes the start date, the segment and the order stores are picked in, shared by all scenarios
and magnitudes, so comparisons are paired.

## Fault definitions
Scenario B adds `m x customers x (2013 revenue per customer)` to `Sales`. Scenario E gives each store
of a segment its last open day's `Sales` and `Customers` for every later day.

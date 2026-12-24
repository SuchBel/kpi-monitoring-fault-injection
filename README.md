# KPI Monitoring Fault-Injection Benchmark

When a business metric goes silently wrong (the pipeline runs, there are no nulls, the schema is
unchanged), which monitoring layer catches it, how fast, and at what false-alarm cost?

**This is a simulation** on a clean public dataset. It does not reproduce any real company's
incident. The faults are ones I designed and injected.

<!-- results:start -->
## Headline results

1. **Detection within 28 days**, calibrated, average of the five scenarios (each counted equally): L1 dbt tests 40%, L2 Elementary 82%, L3 context monitor 89%.
2. **False alarms on clean evaluation days**: L1 dbt tests 0%, L2 Elementary 0%, L3 context monitor 0% (on decoy days: 0%, 2.8%, 2.1%).
3. **Median days to detect** (all detected fault runs pooled): L1 dbt tests 0 (missed 110), L2 Elementary 0 (missed 42), L3 context monitor 0 (missed 27). The smallest segment faults (A and B at 5% and 10%) were caught: L1 dbt tests 0 of 40, L2 Elementary 7 of 40 (median 5 days), L3 context monitor 13 of 40 (median 16 days).

Measured with 10 seeds per scenario and magnitude (230 fault runs), false-alarm budget 2% of 2013 days, Python 3.12.10 on Windows-11-10.0.26200-SP0.

### Where the custom monitor helps, and where it does not

- **A. Segment inflation**: L3 detects more (76%) than the best off-the-shelf layer (L2 Elementary, 66%). Their 95% intervals overlap. Of 50 runs, only L3 caught 5 and only L2 Elementary caught 0.
- **B. Definition change**: L3 adds little: 70% against 68% for L2 Elementary. Of 50 runs, only L3 caught 3 and only L2 Elementary caught 2.
- **C. Duplicate window**: L3 adds little: 100% against 100% for L1 dbt tests. Of 90 runs, only L3 caught 0 and only L1 dbt tests caught 0.
- **D. Silent store drop**: L3 adds little: 100% against 100% for L1 dbt tests. Of 30 runs, only L3 caught 0 and only L1 dbt tests caught 0.
- **E. Stale segment**: L3 adds little: 100% against 100% for L2 Elementary. Of 10 runs, only L3 caught 0 and only L2 Elementary caught 0.

In A and B, the strongest signal on the first alarm day was **sales per customer** in 67 of 67 L2 Elementary detections and 67 of 73 L3 context monitor detections. The injected faults change `Sales` but not `Customers`, so this ratio moves. A fault that moved both together would not show up in it.

### Detection by scenario, calibrated

| scenario | L1 dbt tests | L2 Elementary | L3 context monitor |
|---|---|---|---|
| A. Segment inflation | 0% (0/50, CI 0.0% to 7.1%) | 66% (33/50, CI 52% to 78%) | 76% (38/50, CI 63% to 86%) |
| B. Definition change | 0% (0/50, CI 0.0% to 7.1%) | 68% (34/50, CI 54% to 79%) | 70% (35/50, CI 56% to 81%) |
| C. Duplicate window | 100% (90/90, CI 96% to 100%) | 97% (87/90, CI 91% to 99%) | 100% (90/90, CI 96% to 100%) |
| D. Silent store drop | 100% (30/30, CI 89% to 100%) | 80% (24/30, CI 63% to 90%) | 100% (30/30, CI 89% to 100%) |
| E. Stale segment | 0% (0/10, CI 0% to 28%) | 100% (10/10, CI 72% to 100%) | 100% (10/10, CI 72% to 100%) |

### Time to detect by scenario, calibrated

| scenario | L1 dbt tests | L2 Elementary | L3 context monitor |
|---|---|---|---|
| A. Segment inflation | never (missed 50) | 0 d (IQR 0 to 0), missed 17 | 0 d (IQR 0 to 0), missed 12 |
| B. Definition change | never (missed 50) | 0 d (IQR 0 to 1), missed 16 | 0 d (IQR 0 to 0), missed 15 |
| C. Duplicate window | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 3 | 0 d (IQR 0 to 0), missed 0 |
| D. Silent store drop | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 6 | 0 d (IQR 0 to 0), missed 0 |
| E. Stale segment | never (missed 10) | 4 d (IQR 3.25 to 4), missed 0 | 3 d (IQR 1 to 4.75), missed 0 |

### False alarms (no fault injected)

| setting | day_group | L1 dbt tests | L2 Elementary | L3 context monitor |
|---|---|---|---|---|
| calibrated | clean | 0% (0/236) | 0% (0/236) | 0% (0/236) |
| calibrated | decoy | 0% (0/143) | 2.8% (4/143) | 2.1% (3/143) |
| calibrated | known_gap | 93% (184/198) | 14% (27/198) | 93% (184/198) |
| calibrated | decoy:sunday | 0% (0/54) | 0% (0/54) | 0% (0/54) |
| calibrated | decoy:state_holiday | 0% (0/14) | 29% (4/14) | 14% (2/14) |
| calibrated | decoy:school_holiday | 0% (0/37) | 2.7% (1/37) | 2.7% (1/37) |
| calibrated | decoy:store_closures | 0% (0/67) | 6.0% (4/67) | 3.0% (2/67) |
| calibrated | decoy:promo_start | 0% (0/26) | 0% (0/26) | 0% (0/26) |
| calibrated | decoy:promo_end | 0% (0/25) | 4.0% (1/25) | 0% (0/25) |
| calibrated | decoy:christmas_new_year | 0% (0/6) | 17% (1/6) | 0% (0/6) |
| default | clean | 0% (0/236) | 0% (0/236) | 9.3% (22/236) |
| default | decoy | 0% (0/143) | 12% (17/143) | 24% (35/143) |
| default | known_gap | 93% (184/198) | 24% (47/198) | 94% (187/198) |
| default | decoy:sunday | 0% (0/54) | 9.3% (5/54) | 22% (12/54) |
| default | decoy:state_holiday | 0% (0/14) | 71% (10/14) | 43% (6/14) |
| default | decoy:school_holiday | 0% (0/37) | 14% (5/37) | 35% (13/37) |
| default | decoy:store_closures | 0% (0/67) | 22% (15/67) | 27% (18/67) |
| default | decoy:promo_start | 0% (0/26) | 3.8% (1/26) | 27% (7/26) |
| default | decoy:promo_end | 0% (0/25) | 8.0% (2/25) | 0% (0/25) |
| default | decoy:christmas_new_year | 0% (0/6) | 17% (1/6) | 17% (1/6) |

### Detection by scenario, default settings

| scenario | L1 dbt tests | L2 Elementary | L3 context monitor |
|---|---|---|---|
| A. Segment inflation | 0% (0/50, CI 0.0% to 7.1%) | 78% (39/50, CI 65% to 87%) | 100% (50/50, CI 93% to 100%) |
| B. Definition change | 0% (0/50, CI 0.0% to 7.1%) | 76% (38/50, CI 63% to 86%) | 98% (49/50, CI 90% to 100%) |
| C. Duplicate window | 100% (90/90, CI 96% to 100%) | 97% (87/90, CI 91% to 99%) | 100% (90/90, CI 96% to 100%) |
| D. Silent store drop | 67% (20/30, CI 49% to 81%) | 80% (24/30, CI 63% to 90%) | 100% (30/30, CI 89% to 100%) |
| E. Stale segment | 0% (0/10, CI 0% to 28%) | 0% (0/10, CI 0% to 28%) | 100% (10/10, CI 72% to 100%) |

![Who catches what](results/who_catches_what.png)

![Detection by magnitude](results/detection_calibrated.png)

![Time to detect](results/time_to_detect.png)

![False alarms](results/false_alarms.png)
<!-- results:end -->

## Motivation

Three public incidents motivated the fault types. They are context only; none is reproduced here.

- NinjaCat, [incident report, 13 November 2025](https://docs.ninjacat.io/docs/incident-report-nov-13-2025):
  a performance optimisation changed how data was filtered by advertiser and dashboards showed
  inflated numbers. A customer report came about 18 hours after the deploy. That detection came from
  people, and the daily-grain detection times here are **not comparable** with it.
- Appfigures, [status page, May 2025](https://status.appfigures.com/incidents/r9z9cy7n32bb):
  Google changed what its download metric counted (re-downloads counted as first-time downloads).
- Chartbeat, [status page, August 2025](https://status.chartbeat.com/incidents/9kxszvbcly6c):
  inflated pageviews over a date window, later deduplicated and backfilled.

## What is compared

| Layer | What it is |
|---|---|
| L1 | dbt tests: not_null, unique, accepted_values, relationships, row count, freshness |
| L2 | [Elementary](https://github.com/elementary-data/elementary): volume, freshness, dimension and column anomaly tests |
| L3 | A small context-aware KPI monitor in Python: each store against its own usual value for that kind of day |

```mermaid
flowchart LR
  A[Rossmann CSVs] --> B[Fault injector<br/>corrupted copy + label]
  A --> C[Clean data]
  B --> D[(DuckDB)]
  C --> D
  D --> E[dbt models<br/>staging, fact, KPI mart]
  E --> L1[L1 dbt tests]
  E --> L2[L2 Elementary]
  B --> L3[L3 context monitor]
  C --> L3
  L1 --> M[Replay and metrics]
  L2 --> M
  L3 --> M
  M --> R[results/, charts, report.html]
```

**Fault scenarios:** A segment inflation, B silent definition change, C duplicated rows over a
window, D stores silently missing, E a segment frozen at stale values.

**Fairness:** "calibrated" gives each layer the same false-alarm budget on 2013 data with no faults
(2% of days, also reported at 1%, 5% and 10%). "Default" is each layer's out-of-the-box threshold.
A fault counts as detected only if it causes an alarm, within 28 days, on a day that does not alarm
on the same data without the fault.

## How to run (Windows PowerShell)

1. Download the data from <https://www.kaggle.com/competitions/rossmann-store-sales/data> (sign in
   and accept the competition rules) and put `train.csv` and `store.csv` in `data\raw\`.
2. In the project folder:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
powershell -ExecutionPolicy Bypass -File .\run_all.ps1 -Seeds 10   # trial
powershell -ExecutionPolicy Bypass -File .\run_all.ps1             # 30 seeds, reuses the first 10
```

The results here use 10 seeds, a smaller run than the 30-seed default. All 36 tests passed in that run
(Windows 11, Python 3.12.10).

`test.ps1` runs the tests only. `run_all.ps1 -Fresh` ignores cached runs. `-Workers N` sets how many
runs go in parallel.

## Outputs

- `results/report.html` (built when you run the project, not stored in the repo), PNG charts and CSV tables (`daily_scores.csv` holds every day-level score)
- [docs/incidents/](docs/incidents/): one short blameless write-up per motivating scenario
- [docs/data_notes.md](docs/data_notes.md), [docs/design_decisions.md](docs/design_decisions.md)

## Limitations

- A simulation: injected faults that I designed, on one clean public dataset. Real incidents are
  messier, and I built L3 knowing which faults would be injected.
- Daily grain. Time to detect is in days.
- Scenarios A and B act in similar ways on this data, so they are not two independent findings.
- A and B change `Sales` but not `Customers`, so sales per customer exposes them. A fault that moved
  both together would be harder to catch, and this benchmark does not test one.
- The data has a real gap (180 stores, July to December 2014). It is reported separately, no fault is
  injected into it, and it sits inside Elementary's training window for part of 2015. Alarms there are
  counted apart from false alarms, because rows really are missing.
- One year of calibration means one example of each season and holiday.
- The only evaluation-period December falls inside the data gap, so the Christmas decoy covers just
  1 to 6 January 2014.
- Off the days used to calibrate, realised alarm rates differ from the 2% budget; they are reported
  next to every detection rate.
- Seeds reuse the same days, so runs are not fully independent; the Wilson intervals are optimistic.
- Elementary is run once per faulted dataset over a window of about a year, not once per simulated
  day (see design decisions).

## What I would do next

- Add faults someone else designed, so L3 cannot have been shaped around them.
- Repeat on a second dataset and at hourly grain.
- Give L3 a slow trend adjustment and measure what it costs in detecting gradual faults.

# Blameless review: Segment inflation (injected analog)

This is an injected fault on public data, not an account of the real incident.

## Motivation

NinjaCat, 13 November 2025: a performance optimisation changed how data was filtered by advertiser and dashboards showed inflated numbers. NinjaCat's report says customers reported it first. <https://docs.ninjacat.io/docs/incident-report-nov-13-2025>

## What was injected

From the start date, `Sales` for one StoreType or Assortment segment is multiplied by 1 + m.

## One run, step by step

The middle of the sweep, first seed. All sizes are in the table below.

Seed 0, magnitude 25pct: fault starts 2015-04-14, affects Assortment=a (593 stores, 53,671 rows).

- L1 dbt tests: did not raise a new alarm within 28 days.
- L2 Elementary: alarmed 0 day(s) after the start (strongest signal: mart_sales_per_customer assortment; a; true).
- L3 context monitor: alarmed 0 day(s) after the start (strongest signal: ticket Assortment=a).

## Across all seeds

| magnitude | L1 dbt tests | L2 Elementary | L3 context monitor |
|---|---|---|---|
| 5pct | 0% (0/10, CI 0% to 28%) | 10% (1/10, CI 1.8% to 40%) | 20% (2/10, CI 5.7% to 51%) |
| 10pct | 0% (0/10, CI 0% to 28%) | 20% (2/10, CI 5.7% to 51%) | 60% (6/10, CI 31% to 83%) |
| 25pct | 0% (0/10, CI 0% to 28%) | 100% (10/10, CI 72% to 100%) | 100% (10/10, CI 72% to 100%) |
| 50pct | 0% (0/10, CI 0% to 28%) | 100% (10/10, CI 72% to 100%) | 100% (10/10, CI 72% to 100%) |
| 100pct | 0% (0/10, CI 0% to 28%) | 100% (10/10, CI 72% to 100%) | 100% (10/10, CI 72% to 100%) |

Time to detect:

| magnitude | L1 dbt tests | L2 Elementary | L3 context monitor |
|---|---|---|---|
| 5pct | never (missed 10) | 6 d (IQR 6 to 6), missed 9 | 11.5 d (IQR 8.25 to 14.75), missed 8 |
| 10pct | never (missed 10) | 3.5 d (IQR 2.75 to 4.25), missed 8 | 10.5 d (IQR 2 to 16.75), missed 4 |
| 25pct | never (missed 10) | 0 d (IQR 0 to 1), missed 0 | 0 d (IQR 0 to 0), missed 0 |
| 50pct | never (missed 10) | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 0 |
| 100pct | never (missed 10) | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 0 |

## What I would add

- A comparison of each segment with the rest of the chain at a finer grain (region, format).
- A pre-deploy check that re-computes yesterday's KPIs with old and new query logic.

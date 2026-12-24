# Blameless review: Duplicated data over a window (injected analog)

This is an injected fault on public data, not an account of the real incident.

## Motivation

Chartbeat, July to August 2025: pageview counts were inflated over a date window, later deduplicated and backfilled. <https://status.chartbeat.com/incidents/9kxszvbcly6c>

## What was injected

Rows for a 7, 14 or 30 day window are loaded twice for 10%, 30% or 100% of stores.

## One run, step by step

The middle of the sweep, first seed. All sizes are in the table below.

Seed 0, magnitude 14d_30pct: fault starts 2015-04-14, affects random 30% of stores (334 stores, 4,676 rows).

- L1 dbt tests: alarmed 0 day(s) after the start.
- L2 Elementary: alarmed 0 day(s) after the start (strongest signal: dim_store_type b).
- L3 context monitor: alarmed 0 day(s) after the start (strongest signal: stores all).

## Across all seeds

| magnitude | L1 dbt tests | L2 Elementary | L3 context monitor |
|---|---|---|---|
| 7d_10pct | 100% (10/10, CI 72% to 100%) | 90% (9/10, CI 60% to 98%) | 100% (10/10, CI 72% to 100%) |
| 7d_30pct | 100% (10/10, CI 72% to 100%) | 100% (10/10, CI 72% to 100%) | 100% (10/10, CI 72% to 100%) |
| 7d_100pct | 100% (10/10, CI 72% to 100%) | 100% (10/10, CI 72% to 100%) | 100% (10/10, CI 72% to 100%) |
| 14d_10pct | 100% (10/10, CI 72% to 100%) | 90% (9/10, CI 60% to 98%) | 100% (10/10, CI 72% to 100%) |
| 14d_30pct | 100% (10/10, CI 72% to 100%) | 100% (10/10, CI 72% to 100%) | 100% (10/10, CI 72% to 100%) |
| 14d_100pct | 100% (10/10, CI 72% to 100%) | 100% (10/10, CI 72% to 100%) | 100% (10/10, CI 72% to 100%) |
| 30d_10pct | 100% (10/10, CI 72% to 100%) | 90% (9/10, CI 60% to 98%) | 100% (10/10, CI 72% to 100%) |
| 30d_30pct | 100% (10/10, CI 72% to 100%) | 100% (10/10, CI 72% to 100%) | 100% (10/10, CI 72% to 100%) |
| 30d_100pct | 100% (10/10, CI 72% to 100%) | 100% (10/10, CI 72% to 100%) | 100% (10/10, CI 72% to 100%) |

Time to detect:

| magnitude | L1 dbt tests | L2 Elementary | L3 context monitor |
|---|---|---|---|
| 7d_10pct | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 1 | 0 d (IQR 0 to 0), missed 0 |
| 7d_30pct | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 0 |
| 7d_100pct | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 0 |
| 14d_10pct | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 1 | 0 d (IQR 0 to 0), missed 0 |
| 14d_30pct | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 0 |
| 14d_100pct | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 0 |
| 30d_10pct | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 1 | 0 d (IQR 0 to 0), missed 0 |
| 30d_30pct | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 0 |
| 30d_100pct | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 0 |

## What I would add

- Make the load idempotent (merge on store and date) so a re-run cannot duplicate rows.
- Block publication of the mart while the uniqueness test fails, not just report it.

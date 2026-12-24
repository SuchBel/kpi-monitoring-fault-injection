# Blameless review: Silent definition change (injected analog)

This is an injected fault on public data, not an account of the real incident.

## Motivation

Appfigures, May 2025: Google changed what its download metric counted (re-downloads counted as first-time downloads). <https://status.appfigures.com/incidents/r9z9cy7n32bb>

## What was injected

From the start date, one segment's `Sales` also includes m times customers times the 2013 average revenue per customer. No schema or null change. This analog is close to scenario A in effect, which limits what it can tell apart.

## One run, step by step

The middle of the sweep, first seed. All sizes are in the table below.

Seed 0, magnitude 25pct: fault starts 2015-04-14, affects Assortment=a (593 stores, 53,671 rows).

- L1 dbt tests: did not raise a new alarm within 28 days.
- L2 Elementary: alarmed 1 day(s) after the start (strongest signal: mart_sales_per_customer assortment; a; true).
- L3 context monitor: alarmed 0 day(s) after the start (strongest signal: ticket Assortment=a).

## Across all seeds

| magnitude | L1 dbt tests | L2 Elementary | L3 context monitor |
|---|---|---|---|
| 5pct | 0% (0/10, CI 0% to 28%) | 10% (1/10, CI 1.8% to 40%) | 10% (1/10, CI 1.8% to 40%) |
| 10pct | 0% (0/10, CI 0% to 28%) | 30% (3/10, CI 11% to 60%) | 40% (4/10, CI 17% to 69%) |
| 25pct | 0% (0/10, CI 0% to 28%) | 100% (10/10, CI 72% to 100%) | 100% (10/10, CI 72% to 100%) |
| 50pct | 0% (0/10, CI 0% to 28%) | 100% (10/10, CI 72% to 100%) | 100% (10/10, CI 72% to 100%) |
| 100pct | 0% (0/10, CI 0% to 28%) | 100% (10/10, CI 72% to 100%) | 100% (10/10, CI 72% to 100%) |

Time to detect:

| magnitude | L1 dbt tests | L2 Elementary | L3 context monitor |
|---|---|---|---|
| 5pct | never (missed 10) | 6 d (IQR 6 to 6), missed 9 | 18 d (IQR 18 to 18), missed 9 |
| 10pct | never (missed 10) | 2 d (IQR 1.5 to 4), missed 7 | 11 d (IQR 3.75 to 18.25), missed 6 |
| 25pct | never (missed 10) | 0.5 d (IQR 0 to 1), missed 0 | 0 d (IQR 0 to 0), missed 0 |
| 50pct | never (missed 10) | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 0 |
| 100pct | never (missed 10) | 0 d (IQR 0 to 0), missed 0 | 0 d (IQR 0 to 0), missed 0 |

## What I would add

- A data contract with the upstream owner that names the metric definition and its version.
- Reconciliation against a second, independently produced source (finance, the till system).

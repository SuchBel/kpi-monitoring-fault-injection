# Data notes

Source: Rossmann Store Sales (Kaggle competition), downloaded by hand after accepting the rules.
Only `train.csv` and `store.csv` are used. The files are not committed.

## Columns as found

- `train.csv`: `Store, DayOfWeek, Date, Sales, Customers, Open, Promo, StateHoliday, SchoolHoliday`
- `store.csv`: `Store, StoreType, Assortment, CompetitionDistance, CompetitionOpenSinceMonth,
  CompetitionOpenSinceYear, Promo2, Promo2SinceWeek, Promo2SinceYear, PromoInterval`

## What is in them

| Item | Value |
|---|---|
| Rows in train.csv | 1,017,209 |
| Stores | 1,115 |
| Dates | 2013-01-01 to 2015-07-31 (942 days) |
| Duplicate (Store, Date) pairs | 0 |
| StoreType counts | a 602, b 17, c 148, d 348 |
| Assortment counts | a 593, b 9, c 513 |
| StateHoliday values | "0", "a", "b", "c" (read as text) |
| Open = 0 rows with Sales > 0 | 0 |
| Open = 1 rows with Sales = 0 | 54 |
| Missing values in train.csv | none |

## Things that affect the benchmark

- **Real gap:** 180 stores have no rows from 2014-07-01 to 2014-12-31. One store is also missing on
  2013-01-01.
- `Promo` is the same for every store on a given day, so it describes the day, not the store.
- On Sundays and public holidays only a few dozen stores are open.

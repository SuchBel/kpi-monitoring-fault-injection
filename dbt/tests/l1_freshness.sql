{{ config(tags=['l1'], store_failures=true) }}
-- Daily feed: every calendar day must have data.
with bounds as (select min(sales_date) lo, max(sales_date) hi from {{ ref('stg_sales') }}),
calendar as (select unnest(generate_series(lo, hi, interval 1 day))::date as sales_date from bounds)
select c.sales_date
from calendar c
left join (select distinct sales_date from {{ ref('stg_sales') }}) s using (sales_date)
where s.sales_date is null

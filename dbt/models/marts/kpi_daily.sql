-- Daily KPIs for the whole chain, each StoreType and each Assortment.
with f as (select * from {{ ref('daily_store_sales') }}),
segmented as (
    select 'all' as segment_type, 'all' as segment_value, * from f
    union all
    select 'store_type', store_type, * from f
    union all
    select 'assortment', assortment, * from f
)
select
    sales_date,
    segment_type,
    segment_value,
    bool_or(is_promo)                  as is_promo,
    sum(sales)::bigint                 as total_sales,
    sum(customers)::bigint             as total_customers,
    sum(sales) / nullif(sum(customers), 0) as sales_per_customer,
    count(*) filter (where is_open)    as open_stores,
    count(*)                           as reporting_rows
from segmented
group by all

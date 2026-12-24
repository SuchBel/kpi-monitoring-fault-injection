{{ config(tags=['l1'], store_failures=true) }}
select sales_date, store_id, count(*) as n
from {{ ref('stg_sales') }}
group by 1, 2
having count(*) > 1

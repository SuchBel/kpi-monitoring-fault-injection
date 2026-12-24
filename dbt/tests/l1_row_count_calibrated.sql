{{ config(tags=['l1'], store_failures=true) }}
select sales_date, count(*) as row_count
from {{ ref('stg_sales') }}
group by 1
having count(*) < {{ var('l1_min_share_calibrated') }} * (select count(*) from {{ ref('stg_stores') }})

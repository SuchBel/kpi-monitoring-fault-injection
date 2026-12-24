-- One row per store per day (the KPI "by store").
select s.*, d.store_type, d.assortment
from {{ ref('stg_sales') }} s
join {{ ref('stg_stores') }} d using (store_id)

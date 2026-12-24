{{ config(materialized='view') }}
select
    cast("Date" as date)       as sales_date,
    cast("Store" as integer)   as store_id,
    cast("DayOfWeek" as integer) as day_of_week,
    cast("Sales" as bigint)    as sales,
    cast("Customers" as bigint) as customers,
    "Open" = 1                 as is_open,
    "Promo" = 1                as is_promo,
    cast("StateHoliday" as varchar) as state_holiday,
    "SchoolHoliday" = 1        as is_school_holiday
from {{ source('raw', 'sales') }}

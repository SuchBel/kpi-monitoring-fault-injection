{{ config(materialized='view') }}
select
    cast("Store" as integer) as store_id,
    "StoreType"              as store_type,
    "Assortment"             as assortment,
    "CompetitionDistance"    as competition_distance,
    "Promo2" = 1             as has_promo2
from {{ source('raw', 'stores') }}

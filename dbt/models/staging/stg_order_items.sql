with source as (
    select * from {{ source('raw_postgres', 'order_items') }}
)

select
    lower(trim(order_item_id)) as order_item_id,
    lower(trim(order_id)) as order_id,
    trim(item_name) as item_name,
    nullif(initcap(trim(item_category)), '') as item_category,
    cast(quantity as integer) as quantity,
    cast(unit_price as number(12, 2)) as unit_price,
    cast(line_total as number(12, 2)) as line_total,
    cast(created_at as timestamp_tz) as created_at,
    _ingested_at,
    _source_system,
    _batch_id
from source
where order_item_id is not null
qualify row_number() over (
    partition by lower(trim(order_item_id))
    order by created_at desc, _ingested_at desc
) = 1
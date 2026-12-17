with source as (
    select * from {{ source('raw_postgres', 'orders') }}
)

select
    lower(trim(order_id)) as order_id,
    lower(trim(user_id)) as user_id,
    lower(trim(restaurant_id)) as restaurant_id,
    nullif(lower(trim(courier_id)), '') as courier_id,
    nullif(upper(trim(promo_code)), '') as promo_code,
    lower(trim(order_status)) as order_status,
    cast(delivery_latitude as float) as delivery_latitude,
    cast(delivery_longitude as float) as delivery_longitude,
    cast(subtotal_amount as number(12, 2)) as subtotal_amount,
    cast(delivery_fee as number(12, 2)) as delivery_fee,
    cast(discount_amount as number(12, 2)) as discount_amount,
    cast(total_amount as number(12, 2)) as total_amount,
    cast(placed_at as timestamp_tz) as placed_at,
    cast(preparing_at as timestamp_tz) as preparing_at,
    cast(picked_up_at as timestamp_tz) as picked_up_at,
    cast(delivered_at as timestamp_tz) as delivered_at,
    cast(cancelled_at as timestamp_tz) as cancelled_at,
    cast(updated_at as timestamp_tz) as updated_at,
    _ingested_at,
    _source_system,
    _batch_id
from source
where order_id is not null
qualify row_number() over (
    partition by lower(trim(order_id))
    order by updated_at desc, _ingested_at desc
) = 1
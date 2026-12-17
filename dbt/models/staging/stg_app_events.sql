with source as (
    select * from {{ source('raw_s3', 'app_events') }}
)

select
    lower(trim(event_id)) as event_id,
    lower(trim(session_id)) as session_id,
    nullif(lower(trim(user_id)), '') as user_id,
    nullif(lower(trim(order_id)), '') as order_id,
    nullif(lower(trim(restaurant_id)), '') as restaurant_id,
    lower(trim(event_name)) as event_name,
    cast(event_timestamp as timestamp_tz) as event_timestamp,
    cast(ingested_at as timestamp_tz) as source_ingested_at,
    nullif(upper(trim(promo_code)), '') as promo_code,
    lower(trim(device_platform)) as device_platform,
    trim(app_version) as app_version,
    initcap(trim(city)) as city,
    try_parse_json(event_properties) as event_properties_json,
    try_parse_json(event_properties):cart_value::number(12, 2) as cart_value,
    try_parse_json(event_properties):item_count::integer as item_count,
    cast(year as integer) as event_year,
    cast(month as integer) as event_month,
    cast(day as integer) as event_day,
    _source_s3_key,
    _ingested_at,
    _source_system,
    _batch_id
from source
where event_id is not null
qualify row_number() over (
    partition by lower(trim(event_id))
    order by ingested_at desc, _ingested_at desc
) = 1
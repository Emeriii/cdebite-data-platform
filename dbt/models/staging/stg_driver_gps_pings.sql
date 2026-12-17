with source as (
    select * from {{ source('raw_s3', 'driver_gps_pings') }}
)

select
    lower(trim(ping_id)) as ping_id,
    lower(trim(courier_id)) as courier_id,
    nullif(lower(trim(order_id)), '') as order_id,
    cast(ping_timestamp as timestamp_tz) as ping_timestamp,
    cast(received_at as timestamp_tz) as received_at,
    cast(latitude as float) as latitude,
    cast(longitude as float) as longitude,
    cast(speed_kmh as float) as speed_kmh,
    cast(heading_deg as float) as heading_deg,
    cast(accuracy_m as float) as accuracy_m,
    lower(trim(courier_status)) as courier_status,
    cast(battery_pct as integer) as battery_pct,
    cast(year as integer) as ping_year,
    cast(month as integer) as ping_month,
    cast(day as integer) as ping_day,
    _source_s3_key,
    _ingested_at,
    _source_system,
    _batch_id
from source
where ping_id is not null
qualify row_number() over (
    partition by lower(trim(ping_id))
    order by received_at desc, _ingested_at desc
) = 1
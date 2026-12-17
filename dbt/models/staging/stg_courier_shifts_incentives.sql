with source as (
    select * from {{ source('raw_gsheets', 'courier_shifts_incentives') }}
),

parsed as (
    select
        upper(trim(shift_id)) as shift_id,
        lower(trim(courier_id)) as courier_id,
        initcap(trim(city)) as city,
        lower(trim(vehicle_type)) as vehicle_type,
        coalesce(
            try_to_timestamp_ntz(trim(shift_start_ts)),
            try_to_timestamp_ntz(trim(shift_start_ts), 'YYYY-MM-DD HH24:MI:SS'),
            try_to_timestamp_ntz(trim(shift_start_ts), 'YYYY-MM-DD HH24:MI')
        ) as shift_start_ts,
        coalesce(
            try_to_timestamp_ntz(trim(shift_end_ts)),
            try_to_timestamp_ntz(trim(shift_end_ts), 'YYYY-MM-DD HH24:MI:SS'),
            try_to_timestamp_ntz(trim(shift_end_ts), 'YYYY-MM-DD HH24:MI')
        ) as shift_end_ts,
        coalesce(try_to_number(trim(base_hourly_rate), 10, 2), 0) as base_hourly_rate,
        coalesce(try_to_number(trim(peak_bonus_per_order), 10, 2), 0) as peak_bonus_per_order,
        _ingested_at,
        _source_system,
        _batch_id
    from source
    where shift_id is not null
)

select
    *,
    round(datediff('minute', shift_start_ts, shift_end_ts) / 60.0, 2) as shift_duration_hours
from parsed
qualify row_number() over (
    partition by shift_id
    order by _ingested_at desc
) = 1
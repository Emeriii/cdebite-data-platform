with source as (
    select * from {{ source('raw_postgres', 'couriers') }}
)

select
    lower(trim(courier_id)) as courier_id,
    trim(full_name) as full_name,
    nullif(trim(phone_number), '') as phone_number,
    initcap(trim(city)) as city,
    lower(trim(vehicle_type)) as vehicle_type,
    cast(created_at as timestamp_tz) as created_at,
    _ingested_at,
    _source_system,
    _batch_id
from source
where courier_id is not null
qualify row_number() over (
    partition by lower(trim(courier_id))
    order by created_at desc, _ingested_at desc
) = 1
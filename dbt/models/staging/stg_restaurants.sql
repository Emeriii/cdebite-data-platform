with source as (
    select * from {{source('raw_postgres', 'restaurants')}}
)

select 
    lower(trim(restaurant_id)) as restaurant_id,
    trim(restaurant_name) as restaurant_name,
    initcap(trim(cuisine_type)) as cuisine_type,
    initcap(trim(city)) as city, 
    trim(street_address) as street_address, 
    cast(latitude as float) as latitude,
    cast(longitude as float) as longitude,
    cast(avg_prep_time_mins as integer) as avg_prep_time_mins,
    cast(is_active as boolean) as is_active, 
    cast(created_at as timestamp_tz) as created_at,
    cast(updated_at as timestamp_tz) as updated_at, _ingested_at,
    _source_system,
    _batch_id
from source
where restaurant_id is not null
qualify row_number() over (
    partition by lower(trim(restaurant_id))
    order by updated_at desc, _ingested_at desc
) = 1
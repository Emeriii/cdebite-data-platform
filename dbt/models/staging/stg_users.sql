with source as (
    select * from {{ source('raw_postgres', 'users') }}
)

select
    lower(trim(user_id)) as user_id,
    trim(full_name) as full_name,
    lower(trim(email)) as email,
    nullif(trim(phone_number), '') as phone_number,
    initcap(trim(city)) as city,
    cast(signup_at as timestamp_tz) as signup_at,
    lower(trim(account_status)) as account_status,
    cast(updated_at as timestamp_tz) as updated_at,
    _ingested_at,
    _source_system,
    _batch_id
from source
where user_id is not null
qualify row_number() over (
    partition by lower(trim(user_id))
    order by updated_at desc, _ingested_at desc
) = 1
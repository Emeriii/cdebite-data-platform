with source as (
    select * from {{ source('raw_gsheets', 'restaurant_commission_contracts') }}
)

select
    upper(trim(contract_id)) as contract_id,
    lower(trim(restaurant_id)) as restaurant_id,
    trim(restaurant_name) as restaurant_name,
    try_to_number(trim(commission_pct), 10, 2) as commission_pct,
    cast(try_to_number(trim(commission_pct), 10, 2) / 100.0 as number(10, 4)) as commission_rate,
    coalesce(try_to_number(trim(onboarding_fee), 12, 2), 0) as onboarding_fee,
    try_to_date(trim(effective_from)) as effective_from,
    try_to_date(trim(effective_to)) as effective_to,
    _ingested_at,
    _source_system,
    _batch_id
from source
where contract_id is not null
qualify row_number() over (
    partition by upper(trim(contract_id))
    order by _ingested_at desc
) = 1
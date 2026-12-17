with source as (
    select * from {{ source('raw_postgres', 'payments') }}
)

select
    lower(trim(payment_id)) as payment_id,
    lower(trim(order_id)) as order_id,
    lower(trim(payment_method)) as payment_method,
    lower(trim(payment_status)) as payment_status,
    cast(amount as number(12, 2)) as amount,
    upper(trim(currency)) as currency,
    nullif(trim(provider_txn_ref), '') as provider_txn_ref,
    cast(attempt_number as integer) as attempt_number,
    cast(created_at as timestamp_tz) as created_at,
    cast(updated_at as timestamp_tz) as updated_at,
    _ingested_at,
    _source_system,
    _batch_id
from source
where payment_id is not null
qualify row_number() over (
    partition by lower(trim(payment_id))
    order by updated_at desc, _ingested_at desc
) = 1
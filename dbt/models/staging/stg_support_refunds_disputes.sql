with source as (
    select * from {{ source('raw_gsheets', 'support_refunds_disputes') }}
)

select
    upper(trim(ticket_id)) as ticket_id,
    lower(ltrim(trim(order_id), '#')) as order_id,
    lower(trim(reason)) as refund_reason,
    coalesce(try_to_number(trim(refund_amount), 12, 2), 0) as refund_amount,
    lower(trim(status)) as refund_status,
    coalesce(
        try_to_timestamp_ntz(trim(created_at)),
        try_to_timestamp_ntz(trim(created_at), 'YYYY-MM-DD HH24:MI:SS'),
        try_to_timestamp_ntz(trim(created_at), 'YYYY-MM-DD HH24:MI')
    ) as created_at,
    _ingested_at,
    _source_system,
    _batch_id
from source
where ticket_id is not null
qualify row_number() over (
    partition by upper(trim(ticket_id))
    order by _ingested_at desc
) = 1
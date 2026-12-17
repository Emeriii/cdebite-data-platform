with source as (
    select * from {{ source('raw_gsheets', 'marketing_campaigns_promos') }}
)

select
    upper(trim(col_0)) as campaign_id,
    trim(campaign_name) as campaign_name,
    upper(trim(promo_code)) as promo_code,
    lower(trim(discount_type)) as discount_type,
    coalesce(try_to_number(trim(discount_value), 10, 2), 0) as discount_value,
    coalesce(try_to_number(trim(min_order_subtotal), 10, 2), 0) as min_order_subtotal,
    try_to_date(trim(start_date)) as start_date,
    try_to_date(trim(end_date)) as end_date,
    case
        when upper(trim(target_city)) = 'ALL' then 'All'
        else initcap(trim(target_city))
    end as target_city,
    _ingested_at,
    _source_system,
    _batch_id
from source
where col_0 is not null
qualify row_number() over (
    partition by upper(trim(col_0))
    order by _ingested_at desc
) = 1
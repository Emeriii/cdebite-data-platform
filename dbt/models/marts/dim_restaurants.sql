with restaurants as (
    select * from {{ ref('stg_restaurants') }}
),

latest_contracts as (
    select
        restaurant_id,
        contract_id as current_contract_id,
        commission_pct as current_commission_pct,
        commission_rate as current_commission_rate,
        onboarding_fee as current_onboarding_fee,
        effective_from as current_contract_effective_from,
        effective_to as current_contract_effective_to
    from {{ ref('stg_restaurant_commission_contracts') }}
    qualify row_number() over (
        partition by restaurant_id
        order by effective_to desc, effective_from desc
    ) = 1
),

restaurant_perf as (
    select
        o.restaurant_id,
        count(*) as total_orders,
        count_if(o.order_status = 'delivered') as delivered_orders,
        round(avg(dm.restaurant_prep_mins), 2) as avg_actual_prep_mins,
        round(avg(dm.prep_variance_vs_expected_mins), 2) as avg_prep_variance_mins,
        round(avg(case when dm.is_late_delivery then 1.0 else 0.0 end) * 100, 2) as late_delivery_rate_pct
    from {{ ref('stg_orders') }} as o
    left join {{ ref('int_order_delivery_metrics') }} as dm
        on o.order_id = dm.order_id
    group by o.restaurant_id
)

select
    r.restaurant_id,
    r.restaurant_name,
    r.cuisine_type,
    r.city,
    r.street_address,
    r.latitude,
    r.longitude,
    r.avg_prep_time_mins as expected_prep_time_mins,
    r.is_active,
    r.created_at,
    lc.current_contract_id,
    lc.current_commission_pct,
    lc.current_commission_rate,
    lc.current_onboarding_fee,
    lc.current_contract_effective_from,
    lc.current_contract_effective_to,
    coalesce(rp.total_orders, 0) as total_orders,
    coalesce(rp.delivered_orders, 0) as delivered_orders,
    rp.avg_actual_prep_mins,
    rp.avg_prep_variance_mins,
    rp.late_delivery_rate_pct
from restaurants as r
left join latest_contracts as lc
    on r.restaurant_id = lc.restaurant_id
left join restaurant_perf as rp
    on r.restaurant_id = rp.restaurant_id
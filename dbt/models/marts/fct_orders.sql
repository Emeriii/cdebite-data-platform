with orders as (
    select * from {{ ref('stg_orders') }}
),

restaurants as (
    select
        restaurant_id,
        city as restaurant_city,
        cuisine_type
    from {{ ref('stg_restaurants') }}
),

item_rollup as (
    select
        order_id,
        count(*) as distinct_item_lines,
        sum(quantity) as total_item_quantity
    from {{ ref('stg_order_items') }}
    group by order_id
),

economics as (
    select * from {{ ref('int_order_economics') }}
),

delivery as (
    select * from {{ ref('int_order_delivery_metrics') }}
),

sequenced as (
    select
        o.*,
        row_number() over (partition by o.user_id order by o.placed_at asc, o.order_id asc) as user_order_number
    from orders as o
)

select
    o.order_id,
    o.user_id,
    o.restaurant_id,
    o.courier_id,
    o.promo_code,
    e.contract_id,
    e.shift_id,
    r.restaurant_city as city,
    r.cuisine_type,
    o.order_status,
    to_date(o.placed_at) as order_date,
    extract(hour from o.placed_at) as order_hour,
    dayname(o.placed_at) as order_day_of_week,
    extract(hour from o.placed_at) in (12, 13, 14, 19, 20, 21) as is_peak_hour,
    o.user_order_number,
    o.user_order_number = 1 as is_first_order,
    o.user_order_number > 1 as is_repeat_order,
    o.promo_code is not null as has_promo,
    coalesce(ir.distinct_item_lines, 0) as distinct_item_lines,
    coalesce(ir.total_item_quantity, 0) as total_item_quantity,
    -- Financials & Profitability
    o.subtotal_amount,
    o.delivery_fee,
    o.discount_amount,
    o.total_amount,
    e.commission_pct,
    e.commission_revenue,
    e.gross_platform_revenue,
    e.promo_discount_cost,
    e.allocated_shift_base_cost,
    e.peak_bonus_per_order,
    e.total_courier_cost,
    e.approved_refund_amount,
    e.has_approved_refund,
    e.primary_refund_reason,
    e.net_contribution_margin,
    -- Payments
    e.total_payment_attempts,
    e.failed_payment_attempts,
    e.has_payment_retry,
    e.captured_payment_amount,
    e.primary_payment_method,
    e.latest_payment_status,
    -- Delivery Performance & Telemetry
    o.placed_at,
    o.preparing_at,
    o.picked_up_at,
    o.delivered_at,
    o.cancelled_at,
    d.expected_prep_time_mins,
    d.accept_to_prep_mins,
    d.restaurant_prep_mins,
    d.prep_variance_vs_expected_mins,
    d.courier_transit_mins,
    d.total_delivery_mins,
    d.delivery_distance_km,
    d.gps_ping_count,
    d.avg_courier_speed_kmh,
    d.is_late_delivery,
    d.delay_root_cause
from sequenced as o
left join restaurants as r
    on o.restaurant_id = r.restaurant_id
left join item_rollup as ir
    on o.order_id = ir.order_id
left join economics as e
    on o.order_id = e.order_id
left join delivery as d
    on o.order_id = d.order_id
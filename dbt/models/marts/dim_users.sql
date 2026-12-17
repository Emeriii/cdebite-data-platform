with users as (
    select * from {{ ref('stg_users') }}
),

user_orders as (
    select
        user_id,
        count(*) as total_orders,
        count_if(order_status = 'delivered') as delivered_orders,
        count_if(order_status = 'cancelled') as cancelled_orders,
        count_if(promo_code is not null) as promo_orders_count,
        sum(case when order_status = 'delivered' then total_amount else 0 end) as lifetime_gmv,
        min(placed_at) as first_order_at,
        max(placed_at) as last_order_at,
        min_by(promo_code, placed_at) as first_order_promo_code
    from {{ ref('stg_orders') }}
    group by user_id
)

select
    u.user_id,
    u.full_name,
    u.email,
    u.phone_number,
    u.city,
    u.signup_at,
    u.account_status,
    coalesce(uo.total_orders, 0) as total_orders,
    coalesce(uo.delivered_orders, 0) as delivered_orders,
    coalesce(uo.cancelled_orders, 0) as cancelled_orders,
    coalesce(uo.promo_orders_count, 0) as promo_orders_count,
    coalesce(uo.lifetime_gmv, 0) as lifetime_gmv,
    uo.first_order_at,
    uo.last_order_at,
    uo.first_order_promo_code,
    coalesce(uo.first_order_promo_code is not null, false) as acquired_with_promo,
    coalesce(uo.delivered_orders >= 2, false) as is_repeat_customer
from users as u
left join user_orders as uo
    on u.user_id = uo.user_id
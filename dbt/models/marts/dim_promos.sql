with promos as (
    select * from {{ ref('stg_marketing_campaigns_promos') }}
),

user_totals as (
    select
        user_id,
        count_if(order_status = 'delivered') as user_delivered_orders
    from {{ ref('stg_orders') }}
    group by user_id
),

promo_perf as (
    select
        o.promo_code,
        count(*) as total_orders_with_promo,
        count_if(o.order_status = 'delivered') as delivered_orders_with_promo,
        count(distinct o.user_id) as unique_users_redeemed,
        count(distinct case when ut.user_delivered_orders >= 2 then o.user_id end) as repeat_users_redeemed,
        round(sum(e.promo_discount_cost), 2) as total_discount_cost,
        round(sum(e.gross_platform_revenue), 2) as total_gross_platform_revenue,
        round(sum(e.net_contribution_margin), 2) as total_net_contribution_margin
    from {{ ref('stg_orders') }} as o
    left join {{ ref('int_order_economics') }} as e
        on o.order_id = e.order_id
    left join user_totals as ut
        on o.user_id = ut.user_id
    where o.promo_code is not null
    group by o.promo_code
)

select
    p.campaign_id,
    p.campaign_name,
    p.promo_code,
    p.discount_type,
    p.discount_value,
    p.min_order_subtotal,
    p.start_date,
    p.end_date,
    p.target_city,
    coalesce(pp.total_orders_with_promo, 0) as total_orders_with_promo,
    coalesce(pp.delivered_orders_with_promo, 0) as delivered_orders_with_promo,
    coalesce(pp.unique_users_redeemed, 0) as unique_users_redeemed,
    coalesce(pp.repeat_users_redeemed, 0) as repeat_users_redeemed,
    case
        when coalesce(pp.unique_users_redeemed, 0) > 0
            then round((pp.repeat_users_redeemed / pp.unique_users_redeemed) * 100, 2)
        else 0
    end as repeat_user_rate_pct,
    coalesce(pp.total_discount_cost, 0) as total_discount_cost,
    coalesce(pp.total_gross_platform_revenue, 0) as total_gross_platform_revenue,
    coalesce(pp.total_net_contribution_margin, 0) as total_net_contribution_margin
from promos as p
left join promo_perf as pp
    on p.promo_code = pp.promo_code
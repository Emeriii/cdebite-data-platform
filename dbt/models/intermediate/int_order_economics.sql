with orders as (
    select * from {{ ref('stg_orders') }}
),

contracts as (
    select * from {{ ref('stg_restaurant_commission_contracts') }}
),

shifts as (
    select * from {{ ref('stg_courier_shifts_incentives') }}
),

payments as (
    select * from {{ ref('int_order_payments') }}
),

refunds as (
    select * from {{ ref('int_order_refunds') }}
),

-- Match each order to the restaurant contract active on the day the order was placed (SCD Type 2 join)
order_contracts as (
    select
        o.order_id,
        c.contract_id,
        c.commission_pct,
        c.commission_rate
    from orders as o
    left join contracts as c
        on o.restaurant_id = c.restaurant_id
        and to_date(o.placed_at) between c.effective_from and c.effective_to
    qualify row_number() over (
        partition by o.order_id
        order by c.effective_from desc
    ) = 1
),

-- Match each order to the courier's active shift window and split shift base pay across orders in that shift
order_shifts as (
    select
        o.order_id,
        s.shift_id,
        s.base_hourly_rate,
        s.peak_bonus_per_order,
        s.shift_duration_hours,
        round(s.base_hourly_rate * s.shift_duration_hours, 2) as total_shift_base_pay
    from orders as o
    left join shifts as s
        on o.courier_id = s.courier_id
        and to_timestamp_ntz(o.placed_at) between s.shift_start_ts and s.shift_end_ts
    qualify row_number() over (
        partition by o.order_id
        order by s.shift_start_ts desc
    ) = 1
),

shift_order_counts as (
    select
        shift_id,
        count(*) as orders_in_shift
    from order_shifts
    where shift_id is not null
    group by shift_id
),

order_courier_costs as (
    select
        os.order_id,
        os.shift_id,
        os.base_hourly_rate,
        os.peak_bonus_per_order,
        soc.orders_in_shift,
        case
            when os.shift_id is not null and soc.orders_in_shift > 0
                then round(os.total_shift_base_pay / soc.orders_in_shift, 2)
            else 0
        end as allocated_shift_base_cost
    from order_shifts as os
    left join shift_order_counts as soc
        on os.shift_id = soc.shift_id
)

select
    o.order_id,
    oc.contract_id,
    oc.commission_pct,
    oc.commission_rate,
    occ.shift_id,
    occ.base_hourly_rate,
    coalesce(occ.peak_bonus_per_order, 0) as peak_bonus_per_order,
    coalesce(occ.allocated_shift_base_cost, 0) as allocated_shift_base_cost,
    round(
        coalesce(occ.allocated_shift_base_cost, 0) + coalesce(occ.peak_bonus_per_order, 0),
        2
    ) as total_courier_cost,
    case
        when o.order_status = 'delivered'
            then round(o.subtotal_amount * coalesce(oc.commission_rate, 0), 2)
        else 0
    end as commission_revenue,
    case
        when o.order_status = 'delivered'
            then round(o.subtotal_amount * coalesce(oc.commission_rate, 0) + o.delivery_fee, 2)
        else 0
    end as gross_platform_revenue,
    case
        when o.order_status = 'delivered' then o.discount_amount
        else 0
    end as promo_discount_cost,
    coalesce(p.total_payment_attempts, 0) as total_payment_attempts,
    coalesce(p.failed_payment_attempts, 0) as failed_payment_attempts,
    coalesce(p.has_payment_retry, false) as has_payment_retry,
    coalesce(p.captured_payment_amount, 0) as captured_payment_amount,
    p.primary_payment_method,
    p.latest_payment_status,
    coalesce(r.approved_refund_amount, 0) as approved_refund_amount,
    coalesce(r.has_approved_refund, false) as has_approved_refund,
    r.primary_refund_reason,
    -- Net Contribution Margin = Platform Revenue - Promo Discounts - Courier Cost - Approved Refunds
    round(
        (
            case
                when o.order_status = 'delivered'
                    then (o.subtotal_amount * coalesce(oc.commission_rate, 0)) + o.delivery_fee
                else 0
            end
        )
        - (case when o.order_status = 'delivered' then o.discount_amount else 0 end)
        - (coalesce(occ.allocated_shift_base_cost, 0) + coalesce(occ.peak_bonus_per_order, 0))
        - coalesce(r.approved_refund_amount, 0),
        2
    ) as net_contribution_margin
from orders as o
left join order_contracts as oc
    on o.order_id = oc.order_id
left join order_courier_costs as occ
    on o.order_id = occ.order_id
left join payments as p
    on o.order_id = p.order_id
left join refunds as r
    on o.order_id = r.order_id
with couriers as (
    select * from {{ ref('stg_couriers') }}
),

shift_summary as (
    select
        courier_id,
        count(*) as total_shifts,
        round(sum(shift_duration_hours), 2) as total_scheduled_hours,
        round(avg(base_hourly_rate), 2) as avg_base_hourly_rate,
        round(avg(peak_bonus_per_order), 2) as avg_peak_bonus_per_order
    from {{ ref('stg_courier_shifts_incentives') }}
    group by courier_id
),

delivery_summary as (
    select
        o.courier_id,
        count(*) as assigned_orders,
        count_if(o.order_status = 'delivered') as delivered_orders,
        round(avg(dm.courier_transit_mins), 2) as avg_transit_mins,
        round(avg(dm.delivery_distance_km), 2) as avg_delivery_distance_km,
        round(avg(dm.avg_courier_speed_kmh), 2) as avg_speed_kmh,
        round(avg(case when dm.is_late_delivery then 1.0 else 0.0 end) * 100, 2) as late_delivery_rate_pct
    from {{ ref('stg_orders') }} as o
    left join {{ ref('int_order_delivery_metrics') }} as dm
        on o.order_id = dm.order_id
    where o.courier_id is not null
    group by o.courier_id
)

select
    c.courier_id,
    c.full_name,
    c.phone_number,
    c.city,
    c.vehicle_type,
    c.created_at,
    coalesce(ss.total_shifts, 0) as total_shifts,
    coalesce(ss.total_scheduled_hours, 0) as total_scheduled_hours,
    ss.avg_base_hourly_rate,
    ss.avg_peak_bonus_per_order,
    coalesce(ds.assigned_orders, 0) as assigned_orders,
    coalesce(ds.delivered_orders, 0) as delivered_orders,
    ds.avg_transit_mins,
    ds.avg_delivery_distance_km,
    ds.avg_speed_kmh,
    ds.late_delivery_rate_pct
from couriers as c
left join shift_summary as ss
    on c.courier_id = ss.courier_id
left join delivery_summary as ds
    on c.courier_id = ds.courier_id
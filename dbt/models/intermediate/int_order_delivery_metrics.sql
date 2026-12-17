with orders as (
    select * from {{ ref('stg_orders') }}
),

restaurants as (
    select
        restaurant_id,
        latitude as restaurant_latitude,
        longitude as restaurant_longitude,
        avg_prep_time_mins as expected_prep_time_mins
    from {{ ref('stg_restaurants') }}
),

gps_rollup as (
    select
        order_id,
        count(*) as gps_ping_count,
        round(avg(speed_kmh), 2) as avg_courier_speed_kmh,
        round(max(speed_kmh), 2) as max_courier_speed_kmh,
        round(avg(accuracy_m), 2) as avg_gps_accuracy_m,
        min(battery_pct) as min_courier_battery_pct
    from {{ ref('stg_driver_gps_pings') }}
    where order_id is not null
    group by order_id
),

joined as (
    select
        o.order_id,
        o.order_status,
        r.expected_prep_time_mins,
        round(datediff('second', o.placed_at, o.preparing_at) / 60.0, 2) as accept_to_prep_mins,
        round(datediff('second', o.preparing_at, o.picked_up_at) / 60.0, 2) as restaurant_prep_mins,
        round(datediff('second', o.picked_up_at, o.delivered_at) / 60.0, 2) as courier_transit_mins,
        round(datediff('second', o.placed_at, o.delivered_at) / 60.0, 2) as total_delivery_mins,
        case
            when r.restaurant_latitude is not null
                and r.restaurant_longitude is not null
                and o.delivery_latitude is not null
                and o.delivery_longitude is not null
                then round(
                    haversine(
                        r.restaurant_latitude,
                        r.restaurant_longitude,
                        o.delivery_latitude,
                        o.delivery_longitude
                    ),
                    2
                )
        end as delivery_distance_km,
        coalesce(g.gps_ping_count, 0) as gps_ping_count,
        g.avg_courier_speed_kmh,
        g.max_courier_speed_kmh,
        g.avg_gps_accuracy_m,
        g.min_courier_battery_pct
    from orders as o
    left join restaurants as r
        on o.restaurant_id = r.restaurant_id
    left join gps_rollup as g
        on o.order_id = g.order_id
)

select
    *,
    round(restaurant_prep_mins - expected_prep_time_mins, 2) as prep_variance_vs_expected_mins,
    coalesce(total_delivery_mins > 45, false) as is_late_delivery,
    case
        when order_status = 'cancelled' then 'cancelled'
        when total_delivery_mins is null then 'incomplete_timestamps'
        when total_delivery_mins <= 45 then 'on_time'
        when restaurant_prep_mins > coalesce(expected_prep_time_mins, 20) + 10
            and courier_transit_mins > 20 then 'both_prep_and_transit'
        when restaurant_prep_mins > coalesce(expected_prep_time_mins, 20) + 10 then 'restaurant_prep_delay'
        when courier_transit_mins > 20 then 'courier_transit_delay'
        else 'queue_or_dispatch_delay'
    end as delay_root_cause
from joined
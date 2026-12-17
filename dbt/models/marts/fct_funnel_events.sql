with events as (
    select * from {{ ref('stg_app_events') }}
)

select
    session_id,
    max_by(user_id, event_timestamp) as user_id,
    max_by(order_id, event_timestamp) as order_id,
    max_by(restaurant_id, event_timestamp) as restaurant_id,
    max_by(promo_code, event_timestamp) as promo_code,
    max_by(device_platform, event_timestamp) as device_platform,
    max_by(app_version, event_timestamp) as app_version,
    max_by(city, event_timestamp) as city,
    to_date(min(event_timestamp)) as session_date,
    min(event_timestamp) as session_start_at,
    max(event_timestamp) as session_end_at,
    datediff('second', min(event_timestamp), max(event_timestamp)) as session_duration_secs,
    count(*) as total_events,
    max(cart_value) as max_cart_value,
    max(item_count) as max_item_count,
    count_if(event_name = 'app_opened') > 0 as reached_app_opened,
    count_if(event_name = 'restaurant_viewed') > 0 as reached_restaurant_viewed,
    count_if(event_name = 'item_added') > 0 as reached_item_added,
    count_if(event_name = 'checkout_started') > 0 as reached_checkout_started,
    count_if(event_name = 'order_placed') > 0 as reached_order_placed,
    case
        when count_if(event_name = 'order_placed') > 0 then '5_order_placed'
        when count_if(event_name = 'checkout_started') > 0 then '4_checkout_started'
        when count_if(event_name = 'item_added') > 0 then '3_item_added'
        when count_if(event_name = 'restaurant_viewed') > 0 then '2_restaurant_viewed'
        when count_if(event_name = 'app_opened') > 0 then '1_app_opened'
        else '0_other'
    end as furthest_funnel_step
from events
where session_id is not null
group by session_id
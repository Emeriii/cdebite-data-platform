with items as (
    select * from {{ ref('stg_order_items') }}
),

orders as (
    select
        order_id,
        user_id,
        restaurant_id,
        order_status,
        to_date(placed_at) as order_date,
        placed_at
    from {{ ref('stg_orders') }}
),

restaurants as (
    select
        restaurant_id,
        restaurant_name,
        cuisine_type,
        city
    from {{ ref('stg_restaurants') }}
)

select
    i.order_item_id,
    i.order_id,
    o.user_id,
    o.restaurant_id,
    r.restaurant_name,
    r.cuisine_type,
    r.city,
    o.order_status,
    o.order_date,
    i.item_name,
    i.item_category,
    i.quantity,
    i.unit_price,
    i.line_total,
    i.created_at
from items as i
left join orders as o
    on i.order_id = o.order_id
left join restaurants as r
    on o.restaurant_id = r.restaurant_id
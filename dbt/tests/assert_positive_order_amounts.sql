select
    order_id,
    subtotal_amount,
    delivery_fee,
    discount_amount,
    total_amount
from {{ ref('fct_orders') }}
where subtotal_amount < 0
   or delivery_fee < 0
   or discount_amount < 0
   or total_amount < 0
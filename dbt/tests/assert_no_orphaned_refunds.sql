select
    r.ticket_id,
    r.order_id
from {{ ref('stg_support_refunds_disputes') }} as r
left join {{ ref('fct_orders') }} as o
    on r.order_id = o.order_id
where o.order_id is null
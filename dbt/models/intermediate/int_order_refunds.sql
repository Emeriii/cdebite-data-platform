with refunds as (
    select * from {{ ref('stg_support_refunds_disputes') }}
)

select
    order_id,
    count(*) as total_support_tickets,
    count_if(refund_status = 'approved') as approved_refund_tickets,
    sum(refund_amount) as total_requested_refund_amount,
    sum(case when refund_status = 'approved' then refund_amount else 0 end) as approved_refund_amount,
    max_by(refund_reason, created_at) as primary_refund_reason,
    max_by(refund_status, created_at) as latest_refund_status,
    count_if(refund_status = 'approved') > 0 as has_approved_refund,
    min(created_at) as first_ticket_created_at
from refunds
group by order_id
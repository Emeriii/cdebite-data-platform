with payments as (
    select * from {{ ref('stg_payments') }}
)

select
    order_id,
    count(*) as total_payment_attempts,
    count_if(payment_status in ('failed', 'declined')) as failed_payment_attempts,
    count_if(payment_status in ('succeeded', 'paid', 'completed', 'captured')) as succeeded_payment_attempts,
    max(attempt_number) as max_attempt_number,
    max(attempt_number) > 1 as has_payment_retry,
    sum(
        case
            when payment_status in ('succeeded', 'paid', 'completed', 'captured') then amount
            else 0
        end
    ) as captured_payment_amount,
    max_by(payment_method, updated_at) as primary_payment_method,
    max_by(payment_status, updated_at) as latest_payment_status,
    max_by(currency, updated_at) as currency,
    min(created_at) as first_payment_attempt_at,
    max(updated_at) as latest_payment_updated_at
from payments
group by order_id


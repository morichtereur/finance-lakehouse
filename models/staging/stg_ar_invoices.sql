-- The receivables subledger, one row per customer invoice, converted to EUR
-- at the issue month's rate. Open-item logic lives downstream; this model
-- only types, converts and keys.

with src as (
    select
        invoice_id,
        entity,
        customer_id,
        cast(issue_date as date) as issue_date,
        cast(due_date as date)   as due_date,
        cast(nullif(paid_date, '') as date) as paid_date,
        currency,
        cast(amount as double)   as amount_dc
    from {{ ref('raw_ar_invoices') }}
),

fx as (
    select
        month,
        currency,
        cast(rate_to_eur as double) as rate_to_eur
    from {{ ref('raw_fx_rates') }}
)

select
    s.*,
    s.amount_dc / coalesce(f.rate_to_eur, 1.0) as amount_eur
from src s
left join fx f
    on f.currency = s.currency
    and f.month = {{ year_month('s.issue_date') }}

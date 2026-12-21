-- The payables subledger, one row per vendor invoice, converted to EUR at
-- the issue month's rate.

with src as (
    select
        invoice_id,
        entity,
        vendor_id,
        cast(issue_date as date) as issue_date,
        cast(nullif(paid_date, '') as date) as paid_date,
        currency,
        cast(amount as double)   as amount_dc,
        category
    from {{ ref('raw_ap_invoices') }}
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

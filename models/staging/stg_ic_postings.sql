-- Intercompany journals of all three companies, typed and converted to EUR at
-- the group rate of the posting month. The local ledgers hold business with
-- third parties only, so nothing here is counted twice.

with fx as (
    select
        month,
        currency,
        cast(rate_to_eur as double) as rate_to_eur
    from {{ ref('raw_fx_rates') }}
),

src as (
    select
        entity,
        doc_id,
        cast(line_no as integer)       as line_no,
        cast(posting_date as date)     as posting_date,
        trim(account)                  as account,
        cast(debit as double)          as debit_dc,
        cast(credit as double)         as credit_dc,
        currency,
        partner_entity,
        nullif(trim(ic_reference), '') as ic_reference,
        cast(invoice_eur as double)    as invoice_eur
    from {{ ref('raw_ic_postings') }}
)

select
    s.*,
    {{ year_month('s.posting_date') }}         as posting_month,
    s.debit_dc / coalesce(f.rate_to_eur, 1.0)  as debit_eur,
    s.credit_dc / coalesce(f.rate_to_eur, 1.0) as credit_eur
from src s
left join fx f
    on f.currency = s.currency
    and f.month = {{ year_month('s.posting_date') }}

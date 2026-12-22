-- One row per intercompany invoice, with the seller's booking next to the
-- buyer's. The seller's figure leads: the seller issued the invoice, the buyer
-- only has to book it correctly.
--
-- The cause is decided in this order. A difference under one euro is rounding.
--   missing at buyer / missing at seller   only one side has booked it
--   wrong partner     the buyer named another company as the seller
--   wrong amount      the two sides booked a different invoice amount
--   exchange rate     same invoice amount, but not converted at the group rate
--   booked late       the buyer booked it in a later month
--   none              both sides agree

with seller as (
    select
        ic_reference,
        min(entity)                 as seller,
        min(partner_entity)         as buyer,
        min(posting_month)          as seller_month,
        sum(credit_eur - debit_eur) as seller_eur,
        sum(case when credit_dc > 0 then invoice_eur else -invoice_eur end) as seller_invoice_eur
    from {{ ref('stg_ic_postings') }}
    where account = '4900'
    group by ic_reference
),

buyer as (
    select
        ic_reference,
        min(entity)                 as buyer,
        min(partner_entity)         as seller,
        min(posting_month)          as buyer_month,
        sum(debit_eur - credit_eur) as buyer_eur,
        sum(case when debit_dc > 0 then invoice_eur else -invoice_eur end) as buyer_invoice_eur
    from {{ ref('stg_ic_postings') }}
    where account = '6950'
    group by ic_reference
)

select
    coalesce(s.ic_reference, b.ic_reference) as ic_reference,
    coalesce(s.seller, b.seller)             as seller,
    coalesce(s.buyer, b.buyer)               as buyer,
    s.seller_month,
    b.buyer_month,
    coalesce(s.seller_eur, 0)                as seller_eur,
    coalesce(b.buyer_eur, 0)                 as buyer_eur,
    coalesce(s.seller_eur, 0) - coalesce(b.buyer_eur, 0) as difference_eur,
    case
        when b.ic_reference is null then 'missing at buyer'
        when s.ic_reference is null then 'missing at seller'
        when b.seller <> s.seller or b.buyer <> s.buyer then 'wrong partner'
        when abs(s.seller_invoice_eur - b.buyer_invoice_eur) > 1 then 'wrong amount'
        when abs(s.seller_eur - b.buyer_eur) > 1 then 'exchange rate'
        when b.buyer_month > s.seller_month then 'booked late'
        else 'none'
    end as cause
from seller s
full outer join buyer b on b.ic_reference = s.ic_reference

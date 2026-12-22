-- What was open at each month end, per seller, buyer and cause.
--
-- An invoice the buyer books a month late is open in full at the first month
-- end and gone at the next. A wrong amount stays open, for the difference only,
-- until someone corrects it. A wrong partner leaves the whole invoice open.
--
-- Exchange rate differences are listed but never stop a release: they come from
-- the conversion, not from a missing or wrong booking.

with months as (
    select distinct posting_month as month
    from {{ ref('stg_ic_postings') }}
),

at_month_end as (
    select
        m.month,
        i.seller,
        i.buyer,
        case
            when i.cause in ('booked late', 'wrong amount', 'exchange rate', 'wrong partner')
                and i.buyer_month > m.month then 'booked late'
            else i.cause
        end as cause,
        case
            when i.cause = 'wrong partner' then abs(i.seller_eur)
            when i.buyer_month > m.month then abs(i.seller_eur)
            when i.cause = 'booked late' then 0
            else abs(i.difference_eur)
        end as open_eur
    from months m
    inner join {{ ref('fct_ic_matching') }} i
        on coalesce(i.seller_month, i.buyer_month) <= m.month
    where i.cause <> 'none'
)

select
    month,
    seller,
    buyer,
    cause,
    cause <> 'exchange rate' as can_stop_release,
    count(*)                 as invoices,
    sum(open_eur)            as open_eur
from at_month_end
where open_eur > 0
group by month, seller, buyer, cause

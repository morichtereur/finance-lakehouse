-- Group revenue before and after intercompany business is taken out.
--
-- Revenue and cost are both eliminated at the seller's figure. What the buyer
-- booked differently is not hidden in the result: it stays visible as its own
-- column, positive when the sellers booked more than the buyers.

with third_party as (
    select
        month,
        sum(amount_eur) as revenue_eur
    from {{ ref('fct_pnl_monthly') }}
    where line = 'revenue'
    group by month
),

ic as (
    select
        posting_month as month,
        sum(case when account = '4900' then credit_eur - debit_eur else 0 end) as ic_revenue_eur,
        sum(case when account = '6950' then debit_eur - credit_eur else 0 end) as ic_cost_eur
    from {{ ref('stg_ic_postings') }}
    group by posting_month
)

select
    t.month,
    t.revenue_eur + coalesce(ic.ic_revenue_eur, 0) as revenue_before_eur,
    coalesce(ic.ic_revenue_eur, 0)                 as eliminated_eur,
    t.revenue_eur                                  as revenue_after_eur,
    coalesce(ic.ic_revenue_eur, 0) - coalesce(ic.ic_cost_eur, 0) as unmatched_eur
from third_party t
left join ic on ic.month = t.month

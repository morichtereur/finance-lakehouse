-- Revenue after elimination equals what was invoiced to customers. The first
-- figure comes from the elimination, the second from the customer invoices.

with invoiced as (
    select
        {{ year_month('issue_date') }} as month,
        sum(amount_eur)               as revenue_eur
    from {{ ref('stg_ar_invoices') }}
    group by 1
)

select
    e.month,
    e.revenue_before_eur - e.eliminated_eur as after_elimination,
    i.revenue_eur                           as invoiced_to_customers
from {{ ref('fct_ic_elimination_monthly') }} e
inner join invoiced i on i.month = e.month
where abs(e.revenue_before_eur - e.eliminated_eur - i.revenue_eur) > 0.05

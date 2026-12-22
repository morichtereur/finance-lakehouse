-- One row per month end, seller and buyer: what is open against the volume the
-- two have invoiced since January. The release test reads the latest month.

with months as (
    select distinct posting_month as month
    from {{ ref('stg_ic_postings') }}
),

volume as (
    select
        m.month,
        i.seller,
        i.buyer,
        sum(case
            when coalesce(i.seller_month, i.buyer_month) >= substring(m.month, 1, 4) || '-01'
            then greatest(abs(i.seller_eur), abs(i.buyer_eur)) else 0
        end) as volume_ytd_eur
    from months m
    inner join {{ ref('fct_ic_matching') }} i
        on coalesce(i.seller_month, i.buyer_month) <= m.month
    group by m.month, i.seller, i.buyer
),

open_items as (
    select
        month,
        seller,
        buyer,
        sum(case when can_stop_release then open_eur else 0 end) as open_eur,
        sum(case when can_stop_release then 0 else open_eur end) as fx_difference_eur
    from {{ ref('fct_ic_open_items') }}
    group by month, seller, buyer
)

select
    v.month,
    v.seller,
    v.buyer,
    v.volume_ytd_eur,
    coalesce(o.open_eur, 0)          as open_eur,
    coalesce(o.fx_difference_eur, 0) as fx_difference_eur,
    100.0 * coalesce(o.open_eur, 0) / nullif(v.volume_ytd_eur, 0) as open_pct,
    coalesce(o.open_eur, 0) > {{ var('ic_tolerance_pct') }} / 100.0 * v.volume_ytd_eur as over_tolerance
from volume v
left join open_items o
    on o.month = v.month
    and o.seller = v.seller
    and o.buyer = v.buyer

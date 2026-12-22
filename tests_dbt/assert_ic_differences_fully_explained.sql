-- The unmatched amount in the elimination, added up over all months, has to
-- equal the differences found invoice by invoice. Two routes, one number: the
-- first comes from the journals, the second from the matching.

with elimination as (
    select sum(unmatched_eur) as total from {{ ref('fct_ic_elimination_monthly') }}
),

matching as (
    select sum(difference_eur) as total from {{ ref('fct_ic_matching') }}
)

select e.total as from_journals, m.total as from_matching
from elimination e
cross join matching m
where abs(e.total - m.total) > 0.05

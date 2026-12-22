-- The release rule for intercompany: at the latest month end, no seller and
-- buyer may have more open than the tolerance, measured against what they have
-- invoiced since January. Earlier month ends are history and stop nothing.

select *
from {{ ref('fct_ic_status_monthly') }}
where over_tolerance
    and month = (select max(month) from {{ ref('fct_ic_status_monthly') }})

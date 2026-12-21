-- The chart of accounts, with each account mapped once to a statement and a
-- line. Every P&L and working-capital figure downstream inherits this mapping
-- rather than re-asserting its own.

select
    trim(account) as account,
    account_name,
    statement,
    line
from {{ ref('raw_chart_of_accounts') }}

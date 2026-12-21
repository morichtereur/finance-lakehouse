-- depends_on: {{ ref('release_gate') }}
select * from {{ ref('fct_pnl_monthly') }}

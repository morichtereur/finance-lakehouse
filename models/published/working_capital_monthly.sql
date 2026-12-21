-- depends_on: {{ ref('release_gate') }}
select * from {{ ref('fct_working_capital_monthly') }}

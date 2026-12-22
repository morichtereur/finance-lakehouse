-- depends_on: {{ ref('release_gate') }}
select * from {{ ref('fct_ic_elimination_monthly') }}

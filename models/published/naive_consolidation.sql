-- depends_on: {{ ref('release_gate') }}
select * from {{ ref('fct_naive_consolidation') }}

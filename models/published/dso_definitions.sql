-- depends_on: {{ ref('release_gate') }}
select * from {{ ref('fct_dso_definitions') }}

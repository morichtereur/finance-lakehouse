-- depends_on: {{ ref('release_gate') }}
select * from {{ ref('fct_ic_open_items') }}

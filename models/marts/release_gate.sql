-- One row per build, written only when every test has passed.
--
-- dbt skips a model when a test on something upstream of it fails, but only if
-- the model sits downstream of everything that test reads. A mart built from
-- the ledger alone would therefore not be stopped by a broken AR tie. This
-- model depends on every tested model, so any failure skips it, and the
-- published tables depend on it. A bad build leaves them as they were.

{% set tested = [
    'stg_gl_lines', 'stg_accounts', 'stg_ar_invoices', 'stg_ap_invoices',
    'raw_inventory_snapshots',
    'fct_pnl_monthly', 'fct_working_capital_monthly', 'fct_dso_definitions',
    'fct_naive_consolidation', 'expected_figures',
    'stg_ic_postings', 'fct_ic_matching', 'fct_ic_open_items', 'fct_ic_status_monthly',
    'fct_ic_elimination_monthly'
] %}

select
    '{{ invocation_id }}'                     as build_id,
    '{{ run_started_at.isoformat() }}'        as started_at,
    '{{ target.type }}'                       as engine
    {%- for model in tested %},
    (select count(*) from {{ ref(model) }})   as {{ model }}_rows
    {%- endfor %}

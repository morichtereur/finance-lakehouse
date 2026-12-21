{#- Every figure in the marts as (mart, entity, month, metric, value). -#}
{% macro figure_specs() -%}
    {{ return([
        ('fct_working_capital_monthly', 'entity', [
            'revenue_eur', 'cogs_eur', 'ar_end_eur', 'ap_end_eur', 'inv_end_eur',
            'dso', 'dio', 'dpo', 'ccc']),
        ('fct_dso_definitions', "'GROUP'", [
            'revenue_eur', 'ar_end_eur', 'dso_ending_balance',
            'dso_rolling_quarter', 'dso_countback']),
        ('fct_naive_consolidation', "'GROUP'", [
            'naive_revenue', 'governed_revenue_eur', 'overstatement_eur']),
    ]) }}
{%- endmacro %}

{% macro figures_long() -%}
select 'fct_pnl_monthly' as mart, entity, month, line as metric, amount_eur as value
from {{ ref('fct_pnl_monthly') }}
{%- for mart, entity, metrics in figure_specs() %}
{%- for metric in metrics %}
union all
select '{{ mart }}', {{ entity }}, month, '{{ metric }}', {{ metric }}
from {{ ref(mart) }}
{%- endfor %}
{%- endfor %}
{%- endmacro %}

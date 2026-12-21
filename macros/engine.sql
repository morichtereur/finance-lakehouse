{#- Everything that differs between DuckDB and Databricks lives in this file.
    Models and tests contain only SQL that both engines accept. -#}


{#- Read one raw CSV with every column as text, selected by header name, so a
    renamed or missing column fails the build instead of shifting values. -#}
{% macro read_raw_csv(file_name, columns) -%}
    {{ return(adapter.dispatch('read_raw_csv', 'finance_lakehouse')(file_name, columns)) }}
{%- endmacro %}

{% macro duckdb__read_raw_csv(file_name, columns) -%}
select
    {{ columns | join(',\n    ') }}
from read_csv('{{ raw_path() }}/{{ file_name }}', header = true, all_varchar = true)
{%- endmacro %}

{% macro databricks__read_raw_csv(file_name, columns) -%}
select
    {{ columns | join(',\n    ') }}
from read_files(
    '{{ raw_path() }}/{{ file_name }}',
    format => 'csv',
    header => true,
    inferColumnTypes => false,
    schemaEvolutionMode => 'none'
)
{%- endmacro %}

{% macro raw_path() -%}
    {%- set configured = var('raw_path', '') | trim -%}
    {%- if configured -%}
        {{ configured }}
    {%- elif target.type == 'databricks' -%}
        /Volumes/{{ target.database }}/{{ target.schema }}_raw/landing
    {%- else -%}
        data/raw
    {%- endif -%}
{%- endmacro %}


{#- DD.MM.YYYY text to date. -#}
{% macro parse_german_date(column) -%}
    {{ return(adapter.dispatch('parse_german_date', 'finance_lakehouse')(column)) }}
{%- endmacro %}

{% macro duckdb__parse_german_date(column) -%}
    cast(strptime({{ column }}, '%d.%m.%Y') as date)
{%- endmacro %}

{% macro databricks__parse_german_date(column) -%}
    to_date({{ column }}, 'dd.MM.yyyy')
{%- endmacro %}


{#- Date to 'YYYY-MM' text. -#}
{% macro year_month(column) -%}
    {{ return(adapter.dispatch('year_month', 'finance_lakehouse')(column)) }}
{%- endmacro %}

{% macro duckdb__year_month(column) -%}
    strftime({{ column }}, '%Y-%m')
{%- endmacro %}

{% macro databricks__year_month(column) -%}
    date_format({{ column }}, 'yyyy-MM')
{%- endmacro %}

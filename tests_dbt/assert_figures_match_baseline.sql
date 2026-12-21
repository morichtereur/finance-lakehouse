-- Same figures on every engine. The baseline was exported from the original
-- DuckDB-only project before the port, so this proves two things at once: the
-- port changed nothing, and the engine running now agrees with DuckDB.
--
-- Tolerance: 0.005, half a cent for amounts and half a hundredth of a day for
-- ratios. Sums of doubles may differ in the last bits between engines.

with actual as (
    {{ figures_long() }}
),

expected as (
    select mart, entity, month, metric, value
    from {{ ref('expected_figures') }}
)

select
    coalesce(a.mart, e.mart)     as mart,
    coalesce(a.entity, e.entity) as entity,
    coalesce(a.month, e.month)   as month,
    coalesce(a.metric, e.metric) as metric,
    a.value                      as actual_value,
    e.value                      as expected_value
from actual a
full outer join expected e
    on e.mart = a.mart
    and e.entity = a.entity
    and e.month = a.month
    and e.metric = a.metric
where a.mart is null
    or e.mart is null
    or (a.value is null and e.value is not null)
    or (a.value is not null and e.value is null)
    or abs(a.value - e.value) > 0.005

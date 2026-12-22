"""The complete set of queries the agent can run.

The model picks a name and parameter values. It never sees or writes SQL. All
arithmetic, including every change and percentage, happens here in SQL. The same
text runs on DuckDB and Databricks; :name marks a bound parameter.
"""

import re
from dataclasses import dataclass

from .periods import ALL_MONTHS, FIRST, LAST, label

ENTITIES = ["GROUP", "DE01", "NL01", "PL01"]
METRICS = {
    "dso": ("DSO", "days"), "dio": ("DIO", "days"), "dpo": ("DPO", "days"),
    "ccc": ("cash conversion cycle", "days"),
    "revenue": ("revenue", "eur"), "cogs": ("cost of goods sold", "eur"),
    "receivables": ("trade receivables", "eur"), "payables": ("trade payables", "eur"),
    "inventory": ("inventory", "eur"),
}
METRIC_CASE = """case :metric
        when 'dso' then dso when 'dio' then dio when 'dpo' then dpo when 'ccc' then ccc
        when 'revenue' then revenue_eur when 'cogs' then cogs_eur
        when 'receivables' then ar_end_eur when 'payables' then ap_end_eur
        when 'inventory' then inv_end_eur end"""


@dataclass(frozen=True)
class Fact:
    label: str
    value: float
    unit: str              # days, eur or pct
    change: bool = False   # a difference, shown with its sign

    def text(self) -> str:
        sign = ("+" if self.value > 0 else "−" if self.value < 0 else "") if self.change \
            else ("−" if self.value < 0 else "")
        size = abs(self.value)
        if self.unit == "days":
            return f"{sign}{size:.2f} days"
        if self.unit == "pct":
            return f"{sign}{size:.1f}%"
        if size >= 1_000_000:
            return f"{sign}€{size / 1_000_000:.2f}m"
        return f"{sign}€{size:,.0f}"


@dataclass(frozen=True)
class Column:
    name: str
    label: str             # may use {row columns} and {parameters}
    unit: str              # days, eur, pct, or "metric" to take the unit of :metric
    change: bool = False


@dataclass(frozen=True)
class Query:
    name: str
    purpose: str
    params: dict[str, str]          # name -> kind: entity, metric or month
    sql: str                        # {schema} is the only thing filled in as text
    columns: list[Column]
    note: str = ""         # fixed sentence added to the answer
    hint: str = ""         # what the wording has to cover

    @property
    def compares(self) -> bool:
        """True when the query sets one month against another."""
        return self.name in ("kpi_change", "ccc_drivers", "dso_drivers")

    @property
    def totals(self) -> bool:
        """True when the query adds up every month in a range."""
        return self.name in ("pnl_summary", "naive_overstatement", "ic_elimination")


WHERE_NOTE = ("The data shows where a change came from, not why customers or suppliers "
              "behaved differently.")

QUERIES = {q.name: q for q in [
    Query(
        "kpi_value", "One metric for one entity in one month.",
        {"entity": "entity", "metric": "metric", "month": "month"},
        f"""select {METRIC_CASE} as value
from {{schema}}.working_capital_monthly where entity = :entity and month = :month""",
        [Column("value", "{metric_name}, {entity}, {month_label}", "metric")]),
    Query(
        "kpi_change", "One metric for one entity compared between two months.",
        {"entity": "entity", "metric": "metric", "from_month": "month", "to_month": "month"},
        f"""with v as (select month, {METRIC_CASE} as value
    from {{schema}}.working_capital_monthly
    where entity = :entity and month in (:from_month, :to_month))
select a.value as start_value, b.value as end_value, b.value - a.value as change,
    100.0 * (b.value - a.value) / nullif(abs(a.value), 0) as change_pct
from v a cross join v b where a.month = :from_month and b.month = :to_month""",
        [Column("start_value", "{metric_name}, {entity}, {from_month_label}", "metric"),
         Column("end_value", "{metric_name}, {entity}, {to_month_label}", "metric"),
         Column("change", "change in {metric_name}, {entity}", "metric", True),
         Column("change_pct", "relative change in {metric_name}, {entity}", "pct", True)]),
    Query(
        "kpi_trend", "One metric for one entity, every month in a range (at most 12 months).",
        {"entity": "entity", "metric": "metric", "from_month": "month", "to_month": "month"},
        f"""select month, {METRIC_CASE} as value from {{schema}}.working_capital_monthly
where entity = :entity and month between :from_month and :to_month order by month""",
        [Column("value", "{metric_name}, {entity}, {month_label}", "metric")]),
    Query(
        "compare_entities", "One metric in one month for DE01, NL01 and PL01, highest first. For questions about which entity.",
        {"metric": "metric", "month": "month"},
        f"""select entity, {METRIC_CASE} as value from {{schema}}.working_capital_monthly
where month = :month and entity <> 'GROUP' order by value desc, entity""",
        [Column("value", "{metric_name}, {entity}, {month_label}", "metric")]),
    Query(
        "ccc_drivers",
        "Why the cash conversion cycle moved: the exact split into DSO, DIO and DPO.",
        {"entity": "entity", "from_month": "month", "to_month": "month"},
        """select a.ccc as ccc_start, b.ccc as ccc_end, b.ccc - a.ccc as ccc_change,
    b.dso - a.dso as dso_effect, b.dio - a.dio as dio_effect, a.dpo - b.dpo as dpo_effect,
    b.dpo - a.dpo as dpo_change
from {schema}.working_capital_monthly a cross join {schema}.working_capital_monthly b
where a.entity = :entity and b.entity = :entity
    and a.month = :from_month and b.month = :to_month""",
        [Column("ccc_start", "cash conversion cycle, {entity}, {from_month_label}", "days"),
         Column("ccc_end", "cash conversion cycle, {entity}, {to_month_label}", "days"),
         Column("ccc_change", "change in cash conversion cycle, {entity}", "days", True),
         Column("dso_effect", "effect of DSO on the cash conversion cycle", "days", True),
         Column("dio_effect", "effect of DIO on the cash conversion cycle", "days", True),
         Column("dpo_effect", "effect of DPO on the cash conversion cycle", "days", True),
         Column("dpo_change", "change in DPO itself (a higher DPO shortens the cycle)", "days", True)],
        WHERE_NOTE,
        "State the change in the cash conversion cycle. Then name the largest of the three effects with its figure."),
    Query(
        "dso_drivers",
        "Why DSO moved: DSO, receivables and quarterly revenue per entity and for GROUP.",
        {"from_month": "month", "to_month": "month"},
        """with v as (select entity, month, dso, ar_end_eur,
        sum(revenue_eur) over (partition by entity order by month
            rows between 2 preceding and current row) as revenue_3m
    from {schema}.working_capital_monthly)
select a.entity, a.dso as dso_start, b.dso as dso_end, b.dso - a.dso as dso_change,
    100.0 * (b.ar_end_eur - a.ar_end_eur) / nullif(a.ar_end_eur, 0) as receivables_pct,
    100.0 * (b.revenue_3m - a.revenue_3m) / nullif(a.revenue_3m, 0) as revenue_pct
from v a inner join v b on b.entity = a.entity
where a.month = :from_month and b.month = :to_month
order by case when a.entity = 'GROUP' then 0 else 1 end, abs(b.dso - a.dso) desc""",
        [Column("dso_start", "DSO, {entity}, {from_month_label}", "days"),
         Column("dso_end", "DSO, {entity}, {to_month_label}", "days"),
         Column("dso_change", "change in DSO, {entity}", "days", True),
         Column("receivables_pct", "change in receivables, {entity}", "pct", True),
         Column("revenue_pct", "change in trailing three-month revenue, {entity}", "pct", True)],
        WHERE_NOTE,
        "State the GROUP change in DSO. The entity directly below GROUP in the results moved most: give its "
        "code and its change in DSO, then any entity that moved the other way. Don't mention the order of the results."),
    Query(
        "pnl_summary", "P&L over a range of months: revenue, COGS, gross profit, opex, EBIT, gross margin and EBIT margin.",
        {"entity": "entity", "from_month": "month", "to_month": "month"},
        """with s as (select
        sum(case when line = 'revenue' then amount_eur else 0 end) as revenue,
        sum(case when line = 'cogs' then amount_eur else 0 end) as cogs,
        sum(case when line = 'opex' then amount_eur else 0 end) as opex
    from {schema}.pnl_monthly
    where (:entity = 'GROUP' or entity = :entity) and month between :from_month and :to_month)
select revenue, cogs, revenue - cogs as gross_profit, opex, revenue - cogs - opex as ebit,
    100.0 * (revenue - cogs) / nullif(revenue, 0) as gross_margin,
    100.0 * (revenue - cogs - opex) / nullif(revenue, 0) as ebit_margin from s""",
        [Column(c, "%s, {entity}, {from_month_label} to {to_month_label}" % t, u) for c, t, u in [
            ("revenue", "revenue", "eur"), ("cogs", "cost of goods sold", "eur"),
            ("gross_profit", "gross profit", "eur"), ("opex", "operating expense", "eur"),
            ("ebit", "EBIT", "eur"), ("gross_margin", "gross margin", "pct"),
            ("ebit_margin", "EBIT margin", "pct")]]),
    Query(
        "pnl_year_change", "Growth or change of revenue and EBIT from 2024 to 2025, full years, with the growth rate.",
        {"entity": "entity"},
        """with s as (select
        sum(case when month < '2025-01' and line = 'revenue' then amount_eur else 0 end) as r0,
        sum(case when month >= '2025-01' and line = 'revenue' then amount_eur else 0 end) as r1,
        sum(case when month < '2025-01' then case when line = 'revenue' then amount_eur else -amount_eur end else 0 end) as e0,
        sum(case when month >= '2025-01' then case when line = 'revenue' then amount_eur else -amount_eur end else 0 end) as e1
    from {schema}.pnl_monthly where :entity = 'GROUP' or entity = :entity)
select r0, r1, r1 - r0 as r_change, 100.0 * (r1 - r0) / nullif(r0, 0) as r_pct,
    e0, e1, e1 - e0 as e_change from s""",
        [Column("r0", "revenue, {entity}, 2024", "eur"), Column("r1", "revenue, {entity}, 2025", "eur"),
         Column("r_change", "change in revenue, {entity}", "eur", True),
         Column("r_pct", "relative change in revenue, {entity}", "pct", True),
         Column("e0", "EBIT, {entity}, 2024", "eur"), Column("e1", "EBIT, {entity}, 2025", "eur"),
         Column("e_change", "change in EBIT, {entity}", "eur", True)]),
    Query(
        "dso_by_definition", "GROUP DSO in one month under the three common formulas.",
        {"month": "month"},
        """select dso_countback, dso_ending_balance, dso_rolling_quarter
from {schema}.dso_definitions where month = :month""",
        [Column("dso_countback", "DSO by countback (the governed definition), {month_label}", "days"),
         Column("dso_ending_balance", "DSO by ending balance, {month_label}", "days"),
         Column("dso_rolling_quarter", "DSO by rolling quarter, {month_label}", "days")]),
    Query(
        "naive_overstatement",
        "How far a careless consolidation (PLN read as EUR, doubled file) overstates revenue.",
        {"from_month": "month", "to_month": "month"},
        """select sum(naive_revenue) as naive, sum(governed_revenue_eur) as governed,
    sum(overstatement_eur) as overstatement
from {schema}.naive_consolidation where month between :from_month and :to_month""",
        [Column("naive", "careless revenue, {from_month_label} to {to_month_label}", "eur"),
         Column("governed", "correct revenue, {from_month_label} to {to_month_label}", "eur"),
         Column("overstatement", "overstatement, {from_month_label} to {to_month_label}", "eur")]),
    Query(
        "ic_open_items",
        "Intercompany differences open at one month end: the total, then each seller, buyer and cause, largest first.",
        {"month": "month"},
        """with items as (select * from {schema}.ic_open_items where month = :month)
select 'all companies, exchange rate differences left out' as item, 0 as position,
    coalesce(sum(case when can_stop_release then open_eur else 0 end), 0) as open_amount from items
union all
select seller || ' to ' || buyer || ', cause: ' || cause as item, 1 as position, open_eur as open_amount from items
order by position, open_amount desc, item""",
        [Column("open_amount", "open intercompany difference, {item}, {month_label}", "eur")],
        "",
        "Give the total first. Then name the largest item with its seller, its buyer and its cause, in the words of "
        "the results. If the total is zero, say that nothing is open."),
    Query(
        "ic_elimination",
        "Intercompany elimination over a range of months: group revenue before, the amount eliminated, and after.",
        {"from_month": "month", "to_month": "month"},
        """select sum(revenue_before_eur) as before_amount, sum(eliminated_eur) as eliminated,
    sum(revenue_after_eur) as after_amount
from {schema}.ic_elimination_monthly where month between :from_month and :to_month""",
        [Column("before_amount", "revenue before intercompany elimination, {from_month_label} to {to_month_label}", "eur"),
         Column("eliminated", "intercompany revenue eliminated, {from_month_label} to {to_month_label}", "eur"),
         Column("after_amount", "group revenue after elimination, {from_month_label} to {to_month_label}", "eur")]),
]}


class BadCall(ValueError):
    """The model asked for something outside the catalogue."""


class OutsideData(BadCall):
    """The request is well formed but the data does not cover it."""


def check_call(name: str, params: dict) -> dict[str, str]:
    """Return validated parameters or raise. Nothing unvalidated reaches a database."""
    if name not in QUERIES:
        raise BadCall(f"unknown query {name!r}")
    query = QUERIES[name]
    if not isinstance(params, dict) or set(params) != set(query.params):
        raise BadCall(f"{name} needs exactly these parameters: {sorted(query.params)}")
    for key, kind in query.params.items():
        value = params[key]
        if kind == "entity" and value not in ENTITIES:
            raise BadCall(f"{key} must be one of {ENTITIES}")
        if kind == "metric" and value not in METRICS:
            raise BadCall(f"{key} must be one of {list(METRICS)}")
        if kind == "month":
            if not isinstance(value, str) or not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", value):
                raise BadCall(f"{key} must look like 2025-09")
            if value not in ALL_MONTHS:
                raise OutsideData(f"{value} is outside {FIRST} to {LAST}")
    if "from_month" in params:
        first, last = params["from_month"], params["to_month"]
        if first > last or (first == last and not QUERIES[name].totals):
            raise BadCall("from_month must be before to_month")
        if name == "kpi_trend" and ALL_MONTHS.index(last) - ALL_MONTHS.index(first) > 11:
            raise BadCall("kpi_trend covers at most 12 months")
    return dict(params)


def apply_quarter(name: str, params: dict, quarter: tuple[str, str, str] | None) -> dict:
    """Set the months of a quarter named in the question, whatever the model chose."""
    query = QUERIES.get(name)
    if quarter is None or query is None or not isinstance(params, dict) or "from_month" not in params:
        return params
    before, first, last = quarter
    if query.compares:
        return {**params, "from_month": before, "to_month": last}
    if query.totals:
        return {**params, "from_month": first, "to_month": last}
    return params


def to_facts(query: Query, params: dict, rows: list[dict]) -> list[Fact]:
    facts = []
    for row in rows:
        names = {**params, **{k: v for k, v in row.items() if isinstance(v, str)}}
        for key in ("month", "from_month", "to_month"):
            if key in names:
                names[f"{key}_label"] = label(names[key])
        unit_of_metric = "eur"
        if "metric" in params:
            names["metric_name"], unit_of_metric = METRICS[params["metric"]]
        for column in query.columns:
            if row[column.name] is None:
                continue
            unit = unit_of_metric if column.unit == "metric" else column.unit
            facts.append(Fact(column.label.format(**names), float(row[column.name]), unit, column.change))
    return facts


def catalogue() -> str:
    """The description of the queries that the model sees. It contains no SQL."""
    return "\n".join(f"- {q.name}({', '.join(q.params)}): {q.purpose}" for q in QUERIES.values())

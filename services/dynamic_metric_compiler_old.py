from typing import List, Optional, Literal
import yaml
from jinja2 import Template
import sqlglot

TimeGrain = Literal["day", "week", "month", "none"]

DYNAMIC_SQL_TEMPLATE = """
{% if as_dbt_model %}
{{ "{{ config(materialized='incremental', unique_key='metric_id', incremental_strategy='merge') }}" }}
{% endif %}

WITH
{% for item in compiled_items %}
cte_{{ item.name }} AS (
{% if item.kind == 'derived_fact' %}
    SELECT
        {% if item.effective_grain != 'none' -%}
        DATE_TRUNC('{{ item.effective_grain }}', {{ item.time_column }})::DATE AS period_start,
        {% else -%}
        CURRENT_DATE AS period_start,
        {% endif -%}
        '{{ item.name }}' AS metric_name,
        'derived_fact' AS metric_category,
        ROUND(({{ item.sql }})::NUMERIC, 2) AS value
    FROM {{ item.table_ref }}
    WHERE 1=1
    {% if item.time_filter_applied and start_date %}
      AND {{ item.time_column }} >= '{{ start_date }}'
    {% endif %}
    {% if as_dbt_model and item.time_filter_applied %}
      {{ "{% if is_incremental() %}" }}
      AND {{ item.time_column }} >= (SELECT COALESCE(MAX(period_start), '1900-01-01') FROM {{ "{{ this }}" }})
      {{ "{% endif %}" }}
    {% endif %}
    {% if item.effective_grain != 'none' %}
    GROUP BY 1
    {% endif %}
{% elif item.kind == 'cross_table' %}
    SELECT
        {% if grain != 'none' -%}
        DATE_TRUNC('{{ grain }}', metric_date)::DATE AS period_start,
        {% else -%}
        MAX(metric_date) AS period_start,
        {% endif -%}
        '{{ item.name }}' AS metric_name,
        'cross_table_metric' AS metric_category,
        ROUND(AVG(value)::NUMERIC, 2) AS value
    FROM (
        {{ item.sql_expression | indent(8) }}
    ) sub_{{ item.name }}
    {% if start_date %}
    WHERE metric_date >= '{{ start_date }}'
    {% endif %}
    {% if grain != 'none' %}
    GROUP BY 1
    {% endif %}
{% endif %}
){% if not loop.last %},{% endif %}
{% endfor %}

SELECT
    metric_name || '_' || period_start::TEXT AS metric_id,
    period_start AS metric_date,
    metric_name,
    metric_category,
    value
FROM (
{% for item in compiled_items %}
    SELECT period_start, metric_name, metric_category, value FROM cte_{{ item.name }}
    {% if not loop.last %}UNION ALL{% endif %}
{% endfor %}
) unified_metrics
ORDER BY metric_name, metric_date;
"""


class DbtMetricSQLGenerator:
    def __init__(self, yaml_path: str):
        with open(yaml_path, "r") as f:
            self.spec = yaml.safe_load(f)
        self.model = self.spec["models"][0]
        self.derived_facts = {m["name"]: m for m in self.model.get("derived_facts", [])}
        self.cross_metrics = {m["name"]: m for m in self.model.get("cross_table_metrics", [])}

    def build_sql(
        self,
        requested_metrics: List[str],
        grain: TimeGrain = "none",
        start_date: Optional[str] = None,
        as_dbt_model: bool = False,
        validate_ast: bool = True,
    ) -> str:
        compiled_items = []

        for name in requested_metrics:
            if name in self.derived_facts:
                m = self.derived_facts[name]
                # Only apply time grain if the source table supports time filtering
                effective_grain = grain if m.get("time_filter_applied") else "none"
                table_ref = (
                    f"{{{{ source('ecommerce', '{m['source_table']}') }}}}"
                    if as_dbt_model
                    else f"ecommerce.{m['source_table']}"
                )
                compiled_items.append({
                    "kind": "derived_fact",
                    "name": name,
                    "sql": m["sql"],
                    "time_column": m.get("time_column"),
                    "time_filter_applied": m.get("time_filter_applied", False),
                    "effective_grain": effective_grain,
                    "table_ref": table_ref,
                })
            elif name in self.cross_metrics:
                m = self.cross_metrics[name]
                raw_expr = m["sql_expression"].strip()
                if not as_dbt_model:
                    # Convert dbt source() macros into raw PostgreSQL schema references for direct execution
                    for tbl in m.get("tables_involved", []):
                        raw_expr = raw_expr.replace(
                            f"{{{{ source('ecommerce', '{tbl}') }}}}", f"ecommerce.{tbl}"
                        )
                    # Strip dbt incremental blocks for ad-hoc runtime queries
                    raw_expr = "\n".join(
                        line for line in raw_expr.splitlines()
                        if "{% if is_incremental" not in line
                        and "{% endif %}" not in line
                        and "{{ this }}" not in line
                    )
                compiled_items.append({
                    "kind": "cross_table",
                    "name": name,
                    "sql_expression": raw_expr,
                })
            else:
                raise KeyError(f"Metric '{name}' not found in {self.model['name']} YAML.")

        template = Template(DYNAMIC_SQL_TEMPLATE.strip())
        sql_output = template.render(
            compiled_items=compiled_items,
            grain=grain,
            start_date=start_date,
            as_dbt_model=as_dbt_model,
        )

        if validate_ast and not as_dbt_model:
            sqlglot.transpile(sql_output, read="postgres")

        return sql_output


# ==============================================================================
# Example Usage: Runtime Ad-Hoc Query vs. Full dbt Incremental Model Build
# ==============================================================================
if __name__ == "__main__":
    generator = DbtMetricSQLGenerator("ecommerce_support_metrics.yml")

    # 1. Dynamic runtime query (e.g., triggered by CustomerSupportAssist user asking for monthly trends)
    monthly_trend_sql = generator.build_sql(
        requested_metrics=["order_cancellation_rate", "refund_resolution_time_days", "net_revenue_after_refunds"],
        grain="month",
        start_date="2026-01-01",
        as_dbt_model=False,
    )
    print("--- GENERATED AD-HOC MONTHLY TREND SQL ---")
    print(monthly_trend_sql)

    # 2. Full dbt incremental model file build across all YAML metrics
    all_metrics = list(generator.derived_facts.keys()) + list(generator.cross_metrics.keys())
    dbt_model_sql = generator.build_sql(
        requested_metrics=all_metrics,
        grain="day",
        as_dbt_model=True,
    )
    with open("models/marts/ecommerce_support_metrics.sql", "w") as f:
        f.write(dbt_model_sql + "\n")
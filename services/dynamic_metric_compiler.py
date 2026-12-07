from collections import deque
from typing import Any, Dict, List, Optional, Literal, Tuple, Union
import yaml
from jinja2 import Template
import sqlglot
from pydantic import BaseModel, Field, create_model
from langchain_core.tools import StructuredTool
from pathlib import Path
from core.guardrails import validate_sql_query
from services.db import execute_read_query
from datetime import date, datetime
from decimal import Decimal

TimeGrain = Literal["day", "week", "month", "none"]
FilterOperator = Literal["=", "!=", ">", ">=", "<", "<=", "IN", "NOT IN"]
METRIC_MODEL_PATH = Path(__file__).resolve().parents[1] / "dbt" / "semantic_models" / "customer_support_metrics_new.yml"

MODULAR_SQL_TEMPLATE = """
WITH
{% for item in compiled_items %}
cte_{{ item.name }} AS (
{% if item.kind == 'derived_fact' %}
    SELECT
        {% if item.effective_grain != 'none' and item.effective_grain != 'day' -%}
        DATE_TRUNC('{{ item.effective_grain }}', {{ item.base_alias }}.{{ item.time_column }})::DATE AS period_start,
        {% elif item.effective_grain == 'day' -%}
        {{ item.base_alias }}.{{ item.time_column }}::DATE AS period_start,
        {% else -%}
        CURRENT_DATE AS period_start,
        {% endif -%}
        '{{ item.slice_dim }}' AS dimension_name,
        {{ item.dim_expr }} AS dimension_value,
        '{{ item.name }}' AS metric_name,
        'derived_fact' AS metric_category,
        ROUND(({{ item.qualified_sql }})::NUMERIC, 2) AS value
    FROM {{ item.schema }}.{{ item.source_table }} {{ item.base_alias }}
    {% for join_sql in item.join_clauses %}
    {{ join_sql }}
    {% endfor %}
    WHERE 1=1
    {% if item.time_filter_applied and start_date %}
      AND {{ item.base_alias }}.{{ item.time_column }} >= '{{ start_date }}'::DATE
    {% endif %}
    {% if item.time_filter_applied and end_date %}
      AND {{ item.base_alias }}.{{ item.time_column }} <= '{{ end_date }}'::DATE
    {% endif %}
    {% for where_sql in item.where_clauses %}
      AND {{ where_sql }}
    {% endfor %}
    {% if item.group_cols %}
    GROUP BY {{ item.group_cols }}
    {% endif %}

{% elif item.kind == 'cross_table' %}
    SELECT
        {% if item.effective_grain and item.effective_grain != '' and item.effective_grain != 'none' and item.effective_grain != 'day' -%}
        DATE_TRUNC('{{ item.effective_grain }}', metric_date)::DATE AS period_start,
        {% elif item.effective_grain == 'day' -%}
        metric_date::DATE AS period_start,
        {% else -%}
        MAX(metric_date) AS period_start,
        {% endif -%}
        'none' AS dimension_name,
        'All' AS dimension_value,
        '{{ item.name }}' AS metric_name,
        'cross_table_metric' AS metric_category,
        ROUND(AVG(value)::NUMERIC, 2) AS value
    FROM (
        {{ item.sql_expression | indent(8) }}
    ) sub_{{ item.name }}
    WHERE 1=1
    {% if start_date %}
      AND metric_date >= '{{ start_date }}'::DATE
    {% endif %}
    {% if end_date %}
      AND metric_date <= '{{ end_date }}'::DATE
    {% endif %}
    GROUP BY 1
    
{% endif %}
){% if not loop.last %},{% endif %}
{% endfor %}

SELECT
    period_start AS metric_date,
    dimension_name,
    dimension_value,
    metric_name,
    metric_category,
    value
FROM (
{% for item in compiled_items %}
    SELECT period_start, dimension_name, dimension_value, metric_name, metric_category, value FROM cte_{{ item.name }}
    {% if not loop.last %}UNION ALL{% endif %}
{% endfor %}
) final_results
ORDER BY metric_name, metric_date, dimension_value;
"""


class FilterCondition(BaseModel):
    column: str = Field(description="Dimension or column name to filter on.")
    operator: FilterOperator = Field(default="=", description="SQL comparison operator.")
    value: Union[str, int, float, bool, List[Any]] = Field(
        description="Filter value (or list of values when operator is 'IN' or 'NOT IN')."
    )


class ModularSemanticCompiler:
    """Domain-agnostic, type-aware SQL compiler with BFS join resolution and fan-out protection."""

    def __init__(self, yaml_path: str):
        with open(yaml_path, "r") as f:
            self.spec = yaml.safe_load(f)

        src_block = self.spec["sources"][0] if isinstance(self.spec["sources"], list) else self.spec["sources"]
        self.source_name = src_block["name"]
        self.schema_name = src_block["schema"]

        self.tables: Dict[str, dict] = {}
        self.primary_keys: Dict[str, str] = {}
        self.column_types: Dict[Tuple[str, str], str] = {}
        # adjacency[tbl] = [(neighbor_tbl, local_col, remote_col, is_one_to_many)]
        self.adjacency: Dict[str, List[Tuple[str, str, str, bool]]] = {}
        self.dimension_locations: Dict[str, List[str]] = {}

        self._build_schema_graph(src_block)
        
        model_block = self.spec["models"][0] if isinstance(self.spec["models"], list) else self.spec["models"]
        self.derived_facts = {m["name"]: m for m in model_block.get("derived_facts", [])}
        self.cross_metrics = {m["name"]: m for m in model_block.get("cross_table_metrics", [])}

    def _build_schema_graph(self, src_block: dict):
        """Extracts PKs, FKs, data types, dimensions, and directed cardinality edges from YAML."""
        for tbl in src_block.get("tables", []):
            t_name = tbl["name"]
            self.tables[t_name] = tbl
            self.adjacency.setdefault(t_name, [])

            for col in tbl.get("columns", []):
                c_name = col["name"]
                c_type = col.get("data_type", "varchar").lower()
                self.column_types[(t_name, c_name)] = c_type

                if col.get("primary_key"):
                    self.primary_keys[t_name] = c_name

                if col.get("is_dimension"):
                    self.dimension_locations.setdefault(c_name, []).append(t_name)

                if "foreign_key" in col:
                    target_tbl, target_col = col["foreign_key"].split(".")
                    self.adjacency.setdefault(target_tbl, [])
                    # Child -> Parent (many-to-one, safe from fan-out)
                    self.adjacency[t_name].append((target_tbl, c_name, target_col, False))
                    # Parent -> Child (one-to-many, causes fan-out on parent aggregations)
                    self.adjacency[target_tbl].append((t_name, target_col, c_name, True))

    def _find_join_steps(
        self, base_table: str, target_col: str) -> Optional[Tuple[List[Tuple[str, str, str, str]], bool]]:
        """BFS shortest join path from base_table to target_col, returning (steps, has_fanout)."""
        candidate_tables = self.dimension_locations.get(target_col, [])
        if not candidate_tables:
            candidate_tables = [t for (t, c) in self.column_types if c == target_col]
        if not candidate_tables:
            return None
        if base_table in candidate_tables:
            return [], False

        queue = deque([(base_table, [], False)])
        visited = {base_table}

        while queue:
            curr_tbl, path, fanout = queue.popleft()
            if curr_tbl in candidate_tables:
                return path, fanout
            for neighbor, l_col, r_col, edge_fanout in self.adjacency.get(curr_tbl, []):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(
                        (neighbor, path + [(curr_tbl, neighbor, l_col, r_col)], fanout or edge_fanout)
                    )
        return None

    def _format_dimension_expr(self, alias: str, table: str, col: str) -> str:
        dtype = self.column_types.get((table, col), "varchar")
        if dtype == "boolean":
            return f"CASE WHEN {alias}.{col} THEN 'Yes' ELSE 'No' END"
        if dtype in ("timestamp", "date"):
            return f"TO_CHAR({alias}.{col}, 'YYYY-MM-DD')"
        return f"COALESCE({alias}.{col}::TEXT, 'Unknown')"

    def _cast_literal(self, dtype: str, val: Any) -> str:
        if dtype == "integer":
            return str(int(val))
        if dtype == "numeric":
            return str(float(val))
        if dtype == "boolean":
            return "TRUE" if str(val).lower() in ("true", "1", "yes") else "FALSE"
        if dtype in ("timestamp", "date"):
            safe_val = str(val).replace("'", "''")
            return f"'{safe_val}'::DATE"
        safe_val = str(val).replace("'", "''")
        return f"'{safe_val}'"

    def _format_filter_predicate(self, alias: str, table: str, cond: FilterCondition) -> str:
        dtype = self.column_types.get((table, cond.column), "varchar")
        col_ref = f"{alias}.{cond.column}::DATE" if dtype in ("timestamp", "date") else f"{alias}.{cond.column}"

        if cond.operator in ("IN", "NOT IN"):
            values = cond.value if isinstance(cond.value, list) else [cond.value]
            formatted_items = ", ".join(self._cast_literal(dtype, v) for v in values)
            return f"{col_ref} {cond.operator} ({formatted_items})"

        literal = self._cast_literal(dtype, cond.value)
        return f"{col_ref} {cond.operator} {literal}"

    def _rewrite_base_sql(
        self, sql_expr: str, base_table: str, alias: str = "t0", protect_fanout: bool = False) -> str:
        """Prefixes base columns with `t0.` and upgrades COUNT() to COUNT(DISTINCT) on fan-out joins."""
        base_cols = {c["name"] for c in self.tables[base_table].get("columns", [])}
        base_pk = self.primary_keys.get(base_table)
        parsed = sqlglot.parse_one(sql_expr, read="postgres")

        for col_node in parsed.find_all(sqlglot.exp.Column):
            if col_node.name in base_cols and not col_node.table:
                col_node.set("table", sqlglot.exp.to_identifier(alias))

        if protect_fanout:
            for count_node in parsed.find_all(sqlglot.exp.Count):
                if not isinstance(count_node.this, sqlglot.exp.Distinct):
                    inner_expr = count_node.this
                    # Upgrade COUNT(CASE WHEN cond THEN 1 END) -> COUNT(DISTINCT CASE WHEN cond THEN t0.pk END)
                    if isinstance(inner_expr, sqlglot.exp.Case) and base_pk:
                        for ifs in inner_expr.args.get("ifs", []):
                            if isinstance(ifs.args.get("true"), sqlglot.exp.Literal):
                                ifs.set(
                                    "true",
                                    sqlglot.exp.column(base_pk, table=alias),
                                )
                    count_node.set("this", sqlglot.exp.Distinct(expressions=[inner_expr]))

        return parsed.sql(dialect="postgres")

    def _compile_cross_table_sql(self, metric_def: dict) -> str:
        raw_expr = metric_def["sql_expression"].strip()
        for tbl in metric_def.get("tables_involved", []):
            raw_expr = raw_expr.replace(
                f"{{{{ source('{self.source_name}', '{tbl}') }}}}", f"{self.schema_name}.{tbl}"
            )
        cleaned_lines = [
            line for line in raw_expr.splitlines()
            if "{% if is_incremental" not in line
            and "{% endif %}" not in line
            and "{{ this }}" not in line
        ]
        return "".join(cleaned_lines)

    def build_sql(
        self,
        requested_metrics: List[str],
        grain: TimeGrain = "none",
        slice_by: str = "none",
        filters: Optional[List[Union[FilterCondition, Dict[str, Any]]]] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,) -> str:
        
        compiled_items = []
        parsed_filters = [
            f if isinstance(f, FilterCondition) else FilterCondition(**f)
            for f in (filters or [])
        ]

        for name in requested_metrics:
            if name in self.derived_facts:
                m = self.derived_facts[name]
                src_table = m["source_table"]
                effective_grain = grain if m.get("time_filter_applied") else "none"

                table_aliases: Dict[str, str] = {src_table: "t0"}
                join_clauses: List[str] = []
                any_fanout = False

                def ensure_path(col_name: str) -> Optional[Tuple[str, str]]:
                    nonlocal any_fanout
                    res = self._find_join_steps(src_table, col_name)
                    if res is None:
                        return None
                    steps, fanout = res
                    if fanout:
                        any_fanout = True
                    if not steps:
                        return ("t0", src_table)
                    for prev_tbl, next_tbl, l_col, r_col in steps:
                        if next_tbl not in table_aliases:
                            new_alias = f"t{len(table_aliases)}"
                            table_aliases[next_tbl] = new_alias
                            prev_alias = table_aliases[prev_tbl]
                            join_clauses.append(
                                f"LEFT JOIN {self.schema_name}.{next_tbl} {new_alias} "
                                f"ON {prev_alias}.{l_col} = {new_alias}.{r_col}"
                            )
                    final_tbl = steps[-1]

                    return (table_aliases[final_tbl[1]], final_tbl[1])  #
                    #return (table_aliases[final_tbl], final_tbl)

                # 1. Dimension Slicing
                if slice_by != "none":
                    target = ensure_path(slice_by)
                    if target:
                        alias, tbl = target
                        dim_expr = self._format_dimension_expr(alias, tbl, slice_by)
                        active_slice = slice_by
                    else:
                        dim_expr, active_slice = "'Unsupported Dimension'", slice_by
                else:
                    dim_expr, active_slice = "'All'", "none"

                # 2. Operator-Aware Filters
                where_clauses: List[str] = []
                for cond in parsed_filters:
                    target = ensure_path(cond.column)
                    if target:
                        alias, tbl = target
                        where_clauses.append(self._format_filter_predicate(alias, tbl, cond))

                # 3. Dynamic GROUP BY
                group_cols = []
                if effective_grain != "none":
                    group_cols.append("1")
                if active_slice != "none":
                    group_cols.append("3")

                compiled_items.append({
                    "kind": "derived_fact",
                    "name": name,
                    "schema": self.schema_name,
                    "source_table": src_table,
                    "base_alias": "t0",
                    "qualified_sql": self._rewrite_base_sql(
                        m["sql"], src_table, "t0", protect_fanout=any_fanout
                    ),
                    "time_column": m.get("time_column"),
                    "time_filter_applied": m.get("time_filter_applied", False),
                    "effective_grain": effective_grain,
                    "join_clauses": join_clauses,
                    "where_clauses": where_clauses,
                    "dim_expr": dim_expr,
                    "slice_dim": active_slice,
                    "group_cols": ", ".join(group_cols),
                })

            elif name in self.cross_metrics:
                m = self.cross_metrics[name]
                effective_grain = grain
                compiled_items.append({
                    "kind": "cross_table",
                    "effective_grain": effective_grain,
                    "name": name,
                    "sql_expression": self._compile_cross_table_sql(m),
                })

            else:
                valid = list(self.derived_facts) + list(self.cross_metrics)
                raise ValueError(f"Metric '{name}' not found in semantic YAML. Valid options: {valid}")
        sql_output = Template(MODULAR_SQL_TEMPLATE.strip()).render(
            compiled_items=compiled_items,
            grain=grain,
            start_date=start_date,
            end_date=end_date,
        )
        sqlglot.transpile(sql_output, read="postgres")
        return sql_output

    def as_langchain_tool(self) -> StructuredTool:
        all_metrics = list(self.derived_facts.keys()) + list(self.cross_metrics.keys())
        available_dimensions = ["none"] + sorted(self.dimension_locations.keys())

        DynamicInputSchema = create_model(
            "DynamicSemanticQueryInput",
            metrics=(
                List[str],
                Field(description=f"Metrics to query. Valid values: {all_metrics}"),
            ),
            grain=(
                TimeGrain,
                Field(default="none", description="Time trend grouping: 'day', 'week', 'month', or 'none'."),
            ),
            slice_by=(
                str,
                Field(
                    default="none",
                    description=f"Dimension to slice derived facts by. Valid values: {available_dimensions}",
                ),
            ),
            filters=(
                Optional[List[FilterCondition]],
                Field(
                    default=None,
                    description=(
                        f"Optional filter conditions with column, operator (=, !=, >, >=, <, <=, IN, NOT IN), "
                        f"and value. Filterable dimensions: {sorted(self.dimension_locations.keys())}"
                    ),
                ),
            ),
            start_date=(
                Optional[str],
                Field(default=None, description="Optional ISO start date filter (YYYY-MM-DD)."),
            ),
            end_date=(
                Optional[str],
                Field(default=None, description="Optional ISO end date filter (YYYY-MM-DD)."),
            ),
        )

        return StructuredTool.from_function(
            func=self.build_sql,
            name="query_semantic_metrics",
            description=(
                "Generates type-safe, fan-out-protected, AST-validated SQL from the loaded dbt semantic YAML model."
            ),
            args_schema=DynamicInputSchema,
        )


def generate_semantic_metric_output(metric_name: str, 
       grain: TimeGrain = "none",
       start_date: Optional[str] = None, 
       end_date: Optional[str] = None, 
       slice_by: str = "none",
       filters: Optional[List[Union[FilterCondition, Dict[str, Any]]]] = None,
    ) -> dict[str, Any]:
    compiler = ModularSemanticCompiler(METRIC_MODEL_PATH)
    monthly_trend_sql = compiler.build_sql(
        requested_metrics=[metric_name],
        grain=grain,
        start_date=start_date,
        end_date=end_date,
        slice_by=slice_by,
        filters=filters,
    )
    print(f"--- GENERATED SQL FOR METRIC '{metric_name}' ---")
    print(monthly_trend_sql)
    output = _run_metric_sql(monthly_trend_sql)
    return {
        "metric_name": metric_name,
        "sql": monthly_trend_sql,
        "rows": output,
    }

def generate_semantic_metric(metric_name: str) -> dict[str, Any]:
    compiler = ModularSemanticCompiler(METRIC_MODEL_PATH)
    monthly_trend_sql = compiler.build_sql(
        requested_metrics=[metric_name],
        grain="day",
        start_date="2026-10-01",
        end_date="2026-10-31",
    )
    print(f"--- GENERATED SQL FOR METRIC '{metric_name}' ---")
    print(monthly_trend_sql)
    output = _run_metric_sql(monthly_trend_sql)
    return {
        "metric_name": metric_name,
        "sql": monthly_trend_sql,
        "rows": output,
    }


def _run_metric_sql(sql: str) -> list[dict[str, Any]]:
    guard = validate_sql_query(sql)
    if not guard.allowed or not guard.sanitized_sql:
        raise ValueError(guard.reason or "Metric SQL was rejected by guardrails.")
    rows = execute_read_query(guard.sanitized_sql)
    if not isinstance(rows, list):
        return []
    return [{key: _json_ready(item) for key, item in row.items()} for row in rows]

def _json_ready(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value

# ==============================================================================
# Example Usage: Runtime Ad-Hoc Query vs. Full dbt Incremental Model Build
# ==============================================================================
if __name__ == "__main__":
    
    print(generate_semantic_metric("order_cancellation_rate"))
    print('******')
    # generator = DbtMetricSQLGenerator(METRIC_MODEL_PATH)
    compiler = ModularSemanticCompiler(METRIC_MODEL_PATH)

    # 1. Dynamic runtime query (e.g., triggered by CustomerSupportAssist user asking for monthly trends)
    monthly_trend_sql = compiler.build_sql(
        requested_metrics=["order_cancellation_rate", "refund_resolution_time_days", "net_revenue_after_refunds"],
        grain="month",
        slice_by="customer_tier",
        filters=[
            {"column": "region", "operator": "IN", "value": ["North America", "Europe"]},
            {"column": "total_amount", "operator": ">=", "value": 50},
        ],
        start_date="2026-01-01",
        end_date="2026-10-31"
    )

    print("--- GENERATED AD-HOC MONTHLY TREND SQL ---")
    #print(monthly_trend_sql)

    # 2. Full dbt incremental model file build across all YAML metrics
    '''
    all_metrics = list(compiler.derived_facts.keys()) + list(compiler.cross_metrics.keys())
    dbt_model_sql = compiler.build_sql(
        requested_metrics=all_metrics,
        grain="day"
    )
    with open("sql/ecommerce_support_metrics.sql", "w") as f:
        f.write(dbt_model_sql + "\n")
    '''
{% macro hours_between(start_col, end_col) -%}
  {%- if target.type == 'snowflake' -%}
    DATEDIFF('second', {{ start_col }}, {{ end_col }}) / 3600.0
  {%- elif target.type == 'databricks' -%}
    (UNIX_TIMESTAMP({{ end_col }}) - UNIX_TIMESTAMP({{ start_col }})) / 3600.0
  {%- else -%}
    DATE_DIFF('second', {{ start_col }}, {{ end_col }}) / 3600.0
  {%- endif -%}
{%- endmacro %}

{% macro days_between(start_col, end_col) -%}
  {%- if target.type == 'snowflake' -%}
    DATEDIFF('second', {{ start_col }}, {{ end_col }}) / 86400.0
  {%- elif target.type == 'databricks' -%}
    (UNIX_TIMESTAMP({{ end_col }}) - UNIX_TIMESTAMP({{ start_col }})) / 86400.0
  {%- else -%}
    DATE_DIFF('second', {{ start_col }}, {{ end_col }}) / 86400.0
  {%- endif -%}
{%- endmacro %}

{% macro lookback_start_date(days=7) -%}
  {%- if target.type == 'snowflake' -%}
    DATEADD('day', -{{ days }}, CURRENT_DATE())
  {%- elif target.type == 'databricks' -%}
    DATE_SUB(CURRENT_DATE(), {{ days }})
  {%- else -%}
    DATE_ADD('day', -{{ days }}, CURRENT_DATE)
  {%- endif -%}
{%- endmacro %}

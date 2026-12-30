from __future__ import annotations

from typing import Any, Literal

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from config import settings
from core.guardrails import validate_sql_query
from core.tracing import (
    get_langfuse_langchain_handler,
    langfuse_observation,
    safe_result_preview,
    trace_request_step,
)
from services.db import execute_read_query, fetch_table_schema


class PresentationDecision(BaseModel):
    format: Literal[
        "table",
        "line_chart",
        "bar_chart",
        "stacked_bar_chart",
        "stacked_area_chart",
        "metric",
        "text",
        "summary",
    ]
    title: str
    x_field: str | None = None
    y_field: str | None = None
    series_field: str | None = Field(default=None, description="Column containing the grouped/stacked series category")
    summary_text: str = ""
    bullets: list[str] = Field(default_factory=list)
    reason: str = ""


def determine_presentation(
    rows: list[dict[str, Any]],
    question: str,
    langfuse_handler: Any | None = None,
    request_id: str | None = None,
) -> PresentationDecision:
    few_shot = ""
    try:
        from services.golden_example_store import retrieve_golden_examples

        examples = retrieve_golden_examples("presentation_selection", question, top_k=3)
        if examples:
            few_shot = "\nAPPROVED GOLDEN PRESENTATION EXAMPLES\n" + "\n".join(
                f"- Question: {item['input_text']}\n  Golden output: {item['golden_payload']}"
                for item in examples
            )
    except Exception:
        few_shot = ""
    llm = ChatOpenAI(model=settings.model_name, api_key=settings.openai_api_key, timeout=settings.llm_timeout_seconds, max_retries=1)
    prompt = ChatPromptTemplate.from_messages([
        ("system", """
            You decide how to display customer-support query results.
            Use table for detailed records or 2 or more columns of unordered records.
            Use line_chart for time-series/trend data.
            Use bar_chart for category counts or comparisons.
            Use stacked_bar_chart when rows contain time/category plus a dimension that should be shown as stacked bars.
            Use stacked_area_chart when rows contain time-series values with stacked categories.
            Use metric for exactly one numeric aggregate with no category/time dimension.
            Use text when data is not suitable for table or chart.
            Use summary for narrative answers, recommendations, status explanations, or results that should be communicated as a paragraph with bullet highlights.
            For summary format, populate summary_text with a concise paragraph and bullets with 2-5 key facts.
            Set x_field and y_field to actual keys present in the sample rows.
            Set series_field to the category/dimension key for stacked charts; otherwise null.
            Return only structured output.
            """ + few_shot),
        ("human", "Question: {question}\nRow count: {row_count}\nColumns: {columns}\nSample rows: {sample}"),
    ])
    structured = llm.with_structured_output(PresentationDecision, method="function_calling", strict=False)
    columns = sorted({key for row in rows for key in row.keys()}) if rows else []
    sample = rows[:5]

    handler = langfuse_handler or get_langfuse_langchain_handler()
    invoke_kwargs = {"callbacks": [handler]} if handler is not None else None
    with langfuse_observation(
        "presentation_selection",
        input_payload={"question": question, "row_count": len(rows), "columns": columns, "sample": sample},
        request_id=request_id,
    ) as presentation_span:
        input_payload = {
            "question": question,
            "row_count": len(rows),
            "columns": ", ".join(columns),
            "sample": sample,
        }
        if invoke_kwargs:
            decision = (prompt | structured).invoke(input_payload, config=invoke_kwargs)
        else:
            decision = (prompt | structured).invoke(input_payload)

    if presentation_span is not None:
        presentation_span.update(output=decision.model_dump())
    return decision


def generate_and_execute_query(
    question: str,
    semantic_metric: dict[str, Any] | None = None,
    conversation_context: str | None = None,
    langfuse_handler: Any | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    schema = fetch_table_schema()
    metric_context = semantic_metric or {}
    llm = ChatOpenAI(model=settings.model_name, api_key=settings.openai_api_key, timeout=settings.llm_timeout_seconds, max_retries=1)
    few_shot = ""
    try:
        from services.golden_example_store import retrieve_golden_examples

        examples = retrieve_golden_examples("sql_generation", question, top_k=3)
        if examples:
            few_shot = "\nAPPROVED GOLDEN SQL EXAMPLES\n" + "\n".join(
                f"- Question: {item['input_text']}\n  Golden SQL: {item['golden_payload'].get('sql')}"
                for item in examples
            )
    except Exception:
        few_shot = ""

    prompt = ChatPromptTemplate.from_messages([
        ("system", """
            You are a PostgreSQL SQL generation expert for ECommerceOps-Agent.
            Generate exactly one read-only PostgreSQL SELECT statement.
            Use only allowed tables and the supplied schema.
            Never use INSERT, UPDATE, DELETE, DROP, ALTER, CREATE, MERGE, COPY, or mutations.
            Use table aliases and valid PostgreSQL syntax.
            If a semantic metric definition is supplied, generate SQL based on that definition rather than inventing a metric.
            Conversation context is background for resolving references in the current question, such as "that order" or "the same customer".
            Write SQL for the current question only.
            Return only the SQL statement, without markdown or prose.
            """ + few_shot),
        ("human", "Question: {question}\nSchema: {schema}\nSemantic metric definition: {metric_context}\nConversation context: {conversation_context}"),
    ])

    handler = langfuse_handler or get_langfuse_langchain_handler()
    invoke_kwargs = {"callbacks": [handler]} if handler is not None else None
    sql_inputs = {
        "question": question,
        "schema": schema,
        "metric_context": metric_context,
        "conversation_context": conversation_context or "",
    }
    with langfuse_observation(
        "sql_generation",
        input_payload=sql_inputs,
        request_id=request_id,
    ) as sql_span:
        try:
            if invoke_kwargs:
                sql_response = (prompt | llm).invoke(sql_inputs, config=invoke_kwargs)
            else:
                sql_response = (prompt | llm).invoke(sql_inputs)
        except Exception as exc:
            if request_id:
                trace_request_step("sql_generation_failed", request_id, {
                    "error_type": type(exc).__name__,
                    "error": str(exc)[:500],
                })
            raise

    sql = str(sql_response.content).strip()
    if sql.startswith("```"):
        sql = sql.replace("```sql", "").replace("```", "").strip()

    if sql_span is not None:
        sql_span.update(output={"sql": sql})
    if request_id:
        trace_request_step("sql_generation_completed", request_id, {"sql": sql})

    guard = validate_sql_query(sql)
    if request_id:
        trace_request_step("sql_guardrail_evaluated", request_id, {
            "allowed": guard.allowed,
            "reason": guard.reason,
            "sanitized_sql": guard.sanitized_sql,
        })
    if not guard.allowed:
        return {"status": "blocked", "answer": guard.reason, "sql": sql, "rows": [], "presentation": None}

    if request_id:
        trace_request_step("sql_execution_started", request_id, {"sql": guard.sanitized_sql})
    with langfuse_observation(
        "sql_execution",
        input_payload={"sql": guard.sanitized_sql},
        request_id=request_id,
        metadata={"database": "postgres"},
    ) as execution_span:
        try:
            rows = execute_read_query(guard.sanitized_sql)
        except Exception as exc:
            if request_id:
                trace_request_step("sql_execution_failed", request_id, {
                    "sql": guard.sanitized_sql,
                    "error_type": type(exc).__name__,
                    "error": str(exc)[:500],
                })
            raise

    if not isinstance(rows, list):
        rows = []
    if execution_span is not None:
        execution_span.update(output={"row_count": len(rows)})
    if request_id:
        trace_request_step("sql_execution_completed", request_id, {
            "sql": guard.sanitized_sql,
            "row_count": len(rows),
            "result_columns": sorted({key for row in rows for key in row}),
            "result_preview": safe_result_preview(rows),
        })

    try:
        presentation = determine_presentation(
            rows,
            question,
            langfuse_handler=handler,
            request_id=request_id,
        )
    except Exception as exc:
        if request_id:
            trace_request_step("presentation_selection_failed", request_id, {
                "error_type": type(exc).__name__,
                "error": str(exc)[:500],
            })
        raise
    if request_id:
        trace_request_step(
            "presentation_selection_completed",
            request_id,
            presentation.model_dump(),
        )
    return {
        "status": "ok",
        "answer": "Query completed successfully.",
        "sql": guard.sanitized_sql,
        "rows": rows,
        "presentation": presentation.model_dump(),
    }

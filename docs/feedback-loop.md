# Feedback loop reference

## Ratings

| Value | Meaning | Current handling |
|---|---|---|
| `1` | Positive: the response was helpful/correct | Stored; high-impact positive feedback is sampled at 10% for evaluation |
| `0` | Neutral: neither clearly good nor bad | Stored; no judge job is queued |
| `-1` | Negative: the response was not helpful/correct | Every negative rating is queued for evaluation |

The Streamlit response controls currently offer positive and negative feedback. The API also
accepts `0` for clients that provide a neutral option. Technical failures are also queued. The
positive sample is deterministic per request so retries do not create extra judge work. A request
is high impact when its detected intent is a refund, return, cancellation, or refund-status action,
or its text mentions a payment/refund-status issue.

## Category, intent, and stages

These fields describe different things:

- **Category** describes the kind of issue: `wrong_answer`, `wrong_intent`, `wrong_sql`,
  `wrong_format`, `technical_error`, or `other`. Positive feedback uses `correct`.
- **Intent** is the workflow's detected business intent, such as `lookup_order`,
  `inventory_check`, or `metric_query`. It is copied from the completed workflow; users do not
  need to classify it. If the intent was wrong, choose `wrong_intent` and select
  `intent_detection`; the operations manager supplies the corrected intent during review.
- **Reported stages** are the workflow stages the user believes contributed to the problem:
  `intent_detection`, `sql_generation`, `sql_execution`, and `presentation_selection`. This is a
  multi-select, so select every stage that appears relevant; it is optional when the cause is
  unclear.
- **Correction** is admin-authored during review and contains one or more of `correct_intent`,
  `correct_sql`, and `correct_representation_format`. Users are not asked to provide a golden
  output.

For example, if the detected intent was `general_query` but the request was an order lookup, use
category `wrong_intent`, leave the detected intent as recorded, and select `intent_detection`.
The reviewer records `correct_intent=lookup_order`. If the SQL is wrong and the chart is also misleading, choose the primary category (for example
`wrong_sql`) and select both `sql_generation` (or `sql_execution`, if appropriate) and
`presentation_selection` under reported stages.

## Promoting feedback to golden examples

`task_type` identifies the stage being taught; it is not the business intent or feedback category.
The allowed types are `intent_detection`, `sql_generation`, `sql_execution`, and
`presentation_selection`.

Each promoted row represents one task-specific input and its reviewed golden payload. A single
feedback item can therefore be linked to multiple rows through `source_feedback_id`. The original,
server-captured user request is used as the input for intent, SQL-generation, and presentation
examples; the corrected SQL itself is used as the SQL-execution example input. The reviewer selects
the stages to promote, and each requires corresponding admin-authored correction data. Corrected
SQL passes the existing read-only SQL guardrails. Since raw result rows are not captured, an SQL
example does not claim that a query's data result was independently verified. Repeated identical
promotions for the same feedback/task/input are idempotent.

Promotion requires an operations-manager review with decision `promote`. Pending feedback,
`needs_follow_up`, rejected feedback, and judge output alone cannot be promoted. Retrieved SQL
examples still pass through the existing SQL guardrails and are never executed just because they
were retrieved.

## What the judge evaluates

The judge is intended to assess the **assistant response against server-captured request and
workflow evidence**. It is not a truth detector for whether the user submitted feedback correctly.
The rating, comment, and correction are useful but unverified signals; they must not be treated as
ground truth.

The evaluator receives the original request, final answer, detected intent, workflow status,
generated SQL, row count, result column names, presentation metadata, and a request-scoped trace.
That trace includes SQL generation, guardrail and execution outcomes, a bounded preview (up to
five rows with sensitive columns excluded), and lifecycle reads/actions. Full result sets are not
stored. This lets the judge check whether claims such as an order's shipping status are supported
by the server-read values. If required evidence is absent, it should return `uncertain` rather
than infer success or failure. If all server-captured evidence is missing, the worker records
`uncertain` without asking the judge model.

Lifecycle routes use deterministic server-side SQL and can bypass LLM SQL generation. The judge
must evaluate the selected route, actual SQL/result trace, applicable lifecycle policy, and
approval state. For example, a shipped order's cancellation should create a cancellation approval;
the judge must not expect a return to be initiated or cancellation to be completed before approval.
The Streamlit review table shows the original request, response, user feedback, and judge result.
Only pending rows open the detailed review panel, which supports approve, reject, or approve-and-
promote actions.

The judge verdict and inferred failed stages are stored separately from the user's reported
stages. High-impact requests, non-`pass` verdicts, and verdicts below
`JUDGE_CONFIDENCE_THRESHOLD` (default `0.90`) require operations-manager review. A confident
`pass` on a low-impact request is scored in Langfuse without admin review. The sampled positive
high-impact path ensures that positive feedback is also judged. Neither the judge nor a
thumbs-up/down automatically changes prompts or promotes examples; human review remains the
promotion gate.

## Persistence and retention

User feedback, request evidence, evaluator jobs, evaluator results, reviewer decisions, embedding
cache entries, and golden examples are stored separately in PostgreSQL. Feedback and request
evidence default to 90-day expiry. Automatic cleanup is not enabled yet; implement and approve a
deletion job separately.

Run the numbered migrations and seed the curated reviewed examples using the commands in
[local setup](./local_setup.md). The embedding model must return 1536-dimensional vectors.

from __future__ import annotations

import json
import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import text

from config import settings
from services.db import engine


TASK_TYPES = {
    "intent_detection",
    "sql_generation",
    "sql_execution",
    "presentation_selection",
}
_CORRECTION_FIELDS = {
    "correct_intent",
    "correct_sql",
    "correct_representation_format",
}
_VALID_INTENTS = {
    "general_query",
    "lookup_order",
    "lookup_customer_orders",
    "inventory_check",
    "metric_query",
    "initiate_refund",
    "refund_status",
    "initiate_return",
    "cancel_item",
    "cancel_order",
    "unknown",
}
_VALID_PRESENTATION_FORMATS = {
    "table",
    "line_chart",
    "bar_chart",
    "stacked_bar_chart",
    "stacked_area_chart",
    "metric",
    "text",
    "summary",
}


def _sample_high_impact_positive(request_id: str) -> bool:
    rate = settings.high_impact_positive_sample_rate
    if not 0.0 <= rate <= 1.0:
        raise ValueError("FEEDBACK_HIGH_IMPACT_POSITIVE_SAMPLE_RATE must be between 0 and 1")
    sample_value = int.from_bytes(hashlib.sha256(request_id.encode("utf-8")).digest()[:8], "big")
    return sample_value / 2**64 < rate


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def submit_feedback(
    *,
    user_id: str,
    conversation_id: str | None,
    request_id: str,
    trace_id: str | None,
    rating: int,
    category: str | None = None,
    comment: str | None = None,
    intent: str | None = None,
    failed_stage: str | None = None,
    reported_stages: list[str] | None = None,
    technical_error: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    if rating not in {-1, 0, 1}:
        raise ValueError("rating must be -1, 0, or 1")

    feedback_id = str(uuid.uuid4())
    now = _utc_now()
    expires_at = now + timedelta(days=90)
    stages = list(dict.fromkeys(reported_stages or []))
    invalid_stages = set(stages) - TASK_TYPES
    if invalid_stages:
        raise ValueError(f"Invalid failed stages: {', '.join(sorted(invalid_stages))}")
    with engine.begin() as conn:
        if idempotency_key:
            existing = conn.execute(text("""
                SELECT id, user_id, conversation_id, request_id, trace_id, rating, category, comment,
                       correction, intent, failed_stage, reported_stages, technical_error, evaluator_status,
                       evaluator_verdict, evaluator_confidence, evaluator_reasons, reviewer_status,
                       reviewer_decision, created_at, expires_at
                FROM ecommerce.feedback
                WHERE user_id = :user_id AND request_id = :request_id AND idempotency_key = :key
            """), {"user_id": user_id, "request_id": request_id, "key": idempotency_key}).mappings().first()
            if existing:
                return _serialize_feedback(existing)

        evidence_row = conn.execute(text("""
            SELECT evidence, is_high_impact
            FROM ecommerce.agent_request_evidence
            WHERE request_id = :request_id AND user_id = :user_id
        """), {"request_id": request_id, "user_id": user_id}).mappings().first()
        if not evidence_row:
            raise ValueError("No matching server-captured request evidence was found")
        intent = (evidence_row["evidence"] or {}).get("intent")
        is_high_impact = bool(evidence_row["is_high_impact"])
        sampled_positive = rating == 1 and is_high_impact and _sample_high_impact_positive(request_id)
        evaluator_status = (
            "pending"
            if rating == -1 or technical_error or sampled_positive
            else "skipped"
        )

        conn.execute(text("""
            INSERT INTO ecommerce.feedback
                (id, user_id, conversation_id, request_id, trace_id, rating, category, comment,
                 intent, failed_stage, reported_stages, technical_error, is_high_impact, evaluator_status,
                 reviewer_status, idempotency_key, created_at, updated_at, expires_at)
            VALUES
                (:id, :user_id, :conversation_id, :request_id, :trace_id, :rating, :category, :comment,
                 :intent, :failed_stage, CAST(:reported_stages AS jsonb),
                 CAST(:technical_error AS jsonb),
                 :is_high_impact, :evaluator_status, :reviewer_status, :idempotency_key, :now, :now, :expires_at)
        """), {
            "id": feedback_id,
            "user_id": user_id,
            "conversation_id": conversation_id,
            "request_id": request_id,
            "trace_id": trace_id or request_id,
            "rating": rating,
            "category": category,
            "comment": comment,
            "intent": intent,
            "failed_stage": failed_stage,
            "reported_stages": json.dumps(stages),
            "technical_error": json.dumps(technical_error) if technical_error else None,
            "is_high_impact": is_high_impact,
            "evaluator_status": evaluator_status,
            "reviewer_status": "pending" if evaluator_status == "pending" else "not_required",
            "idempotency_key": idempotency_key,
            "now": now,
            "expires_at": expires_at,
        })

        if evaluator_status == "pending":
            conn.execute(text("""
                INSERT INTO ecommerce.agent_evaluator_jobs
                    (id, feedback_id, job_type, status, attempts, max_attempts, available_at, created_at, updated_at)
                VALUES (:id, :feedback_id, 'llm_judge', 'pending', 0, 5, :now, :now, :now)
            """), {"id": str(uuid.uuid4()), "feedback_id": feedback_id, "now": now})

    return get_feedback(feedback_id, user_id)


def _serialize_feedback(row: Any) -> dict[str, Any]:
    item = dict(row)
    for key in ("created_at", "updated_at", "reviewed_at", "expires_at"):
        if hasattr(item.get(key), "isoformat"):
            item[key] = item[key].isoformat()
    return item


def get_feedback(feedback_id: str, user_id: str | None = None) -> dict[str, Any]:
    params: dict[str, Any] = {"id": feedback_id}
    owner_filter = " AND user_id = :user_id" if user_id else ""
    if user_id:
        params["user_id"] = user_id
    with engine.connect() as conn:
        row = conn.execute(text(f"""
            SELECT * FROM ecommerce.feedback
            WHERE id = :id{owner_filter}
        """), params).mappings().first()
    return _serialize_feedback(row) if row else None


def list_feedback(
    *,
    reviewer_status: str | None = None,
    evaluator_status: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    clauses = ["expires_at > :now"]
    params: dict[str, Any] = {"now": _utc_now(), "limit": min(limit, 500)}
    if reviewer_status:
        clauses.append("reviewer_status = :reviewer_status")
        params["reviewer_status"] = reviewer_status
    if evaluator_status:
        clauses.append("evaluator_status = :evaluator_status")
        params["evaluator_status"] = evaluator_status
    qualified_clauses = [f"f.{clause}" for clause in clauses]
    with engine.connect() as conn:
        rows = conn.execute(text(f"""
            SELECT f.*,
                   jsonb_build_object(
                       'original_message', COALESCE(
                           e.evidence->'original_message',
                           e.evidence->'user_message'
                       ),
                       'user_message', e.evidence->'user_message',
                       'intent', e.evidence->'intent',
                       'answer', e.evidence->'answer',
                       'status', e.evidence->'status'
                   ) AS request_evidence
            FROM ecommerce.feedback AS f
            LEFT JOIN ecommerce.agent_request_evidence AS e
              ON e.request_id = f.request_id AND e.user_id = f.user_id
            WHERE {' AND '.join(qualified_clauses)}
            ORDER BY f.created_at DESC
            LIMIT :limit
        """), params).mappings()
        return [_serialize_feedback(row) for row in rows]


def get_feedback_evidence(feedback_id: str) -> dict[str, Any] | None:
    with engine.connect() as conn:
        row = conn.execute(text("""
            SELECT e.evidence
            FROM ecommerce.feedback AS f
            JOIN ecommerce.agent_request_evidence AS e
              ON e.request_id = f.request_id AND e.user_id = f.user_id
            WHERE f.id = :id
        """), {"id": feedback_id}).mappings().first()
    return row["evidence"] if row else None


def review_feedback(
    feedback_id: str,
    *,
    reviewer_status: str,
    reviewer_decision: str,
    reviewed_by: str,
    review_comments: str | None = None,
    correction: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if reviewer_status not in {"pending", "approved", "rejected"}:
        raise ValueError("reviewer_status must be pending, approved, or rejected")
    if reviewer_decision not in {"approve", "promote", "reject", "needs_follow_up"}:
        raise ValueError("Invalid reviewer decision")
    expected_status = {
        "approve": "approved",
        "promote": "approved",
        "reject": "rejected",
        "needs_follow_up": "pending",
    }[reviewer_decision]
    if reviewer_status != expected_status:
        raise ValueError(f"{reviewer_decision} decisions require reviewer_status={expected_status}")
    correction_values = {
        key: str(value).strip()
        for key, value in (correction or {}).items()
        if key in _CORRECTION_FIELDS and value is not None and str(value).strip()
    }
    if correction and set(correction) - _CORRECTION_FIELDS:
        raise ValueError("Correction contains unsupported fields")
    if correction_values.get("correct_intent") not in _VALID_INTENTS and "correct_intent" in correction_values:
        raise ValueError("Invalid corrected intent")
    if (
        correction_values.get("correct_representation_format") not in _VALID_PRESENTATION_FORMATS
        and "correct_representation_format" in correction_values
    ):
        raise ValueError("Invalid corrected representation format")
    if reviewer_decision == "promote" and not correction_values:
        raise ValueError("At least one admin correction is required before promotion")
    now = _utc_now()
    with engine.begin() as conn:
        row = conn.execute(text("""
            UPDATE ecommerce.feedback
            SET reviewer_status = :reviewer_status,
                reviewer_decision = :reviewer_decision,
                reviewed_by = :reviewed_by,
                review_comments = :review_comments,
                correction = CAST(:correction AS jsonb),
                reviewed_at = :now,
                updated_at = :now
            WHERE id = :id AND reviewer_status = 'pending'
            RETURNING *
        """), {
            "id": feedback_id,
            "reviewer_status": reviewer_status,
            "reviewer_decision": reviewer_decision,
            "reviewed_by": reviewed_by,
            "review_comments": review_comments,
            "correction": json.dumps(correction_values),
            "now": now,
        }).mappings().first()
        if not row:
            exists = conn.execute(
                text("SELECT 1 FROM ecommerce.feedback WHERE id = :id"),
                {"id": feedback_id},
            ).first()
            if exists:
                raise ValueError("Feedback is no longer pending review")
    if not row:
        raise KeyError("Feedback not found")
    return _serialize_feedback(row)


def promote_feedback_examples(
    feedback_id: str,
    *,
    task_types: list[str],
    reviewed_by: str,
) -> list[dict[str, Any]]:
    requested_tasks = list(dict.fromkeys(task_types))
    invalid_tasks = set(requested_tasks) - TASK_TYPES
    if invalid_tasks:
        raise ValueError(f"Invalid task types: {', '.join(sorted(invalid_tasks))}")
    if not requested_tasks:
        raise ValueError("Select at least one task type to promote")

    from core.guardrails import validate_sql_query
    from services.golden_example_store import create_pending_golden_example

    feedback = get_feedback(feedback_id)
    if not feedback:
        raise KeyError("Feedback not found")
    if feedback.get("reviewer_status") != "approved" or feedback.get("reviewer_decision") != "promote":
        raise PermissionError("Feedback must be explicitly approved for promotion")
    with engine.connect() as conn:
        evidence_row = conn.execute(text("""
            SELECT evidence
            FROM ecommerce.agent_request_evidence
            WHERE request_id = :request_id AND user_id = :user_id
        """), {"request_id": feedback["request_id"], "user_id": feedback["user_id"]}).mappings().first()
    if not evidence_row:
        raise ValueError("Server-captured request evidence is required for promotion")
    user_message = str((evidence_row["evidence"] or {}).get("user_message") or "")
    if not user_message:
        raise ValueError("The original user message is missing from request evidence")

    correction = feedback.get("correction") or {}
    examples: dict[str, tuple[str, dict[str, Any]]] = {}
    if correction.get("correct_intent"):
        examples["intent_detection"] = (user_message, {"intent": correction["correct_intent"]})
    if correction.get("correct_sql"):
        sql_guard = validate_sql_query(str(correction["correct_sql"]))
        if not sql_guard.allowed or not sql_guard.sanitized_sql:
            raise ValueError(f"Corrected SQL failed existing guardrails: {sql_guard.reason}")
        examples["sql_generation"] = (user_message, {"sql": sql_guard.sanitized_sql})
        examples["sql_execution"] = (
            sql_guard.sanitized_sql,
            {
                "sql": sql_guard.sanitized_sql,
                "guardrail_allowed": True,
                "execution_result_reviewed": False,
            },
        )
    if correction.get("correct_representation_format"):
        examples["presentation_selection"] = (
            user_message,
            {"format": correction["correct_representation_format"]},
        )

    missing = [task for task in requested_tasks if task not in examples]
    if missing:
        raise ValueError(f"Admin correction is missing task data for: {', '.join(missing)}")

    return [
        create_pending_golden_example(
            task_type=task,
            input_text=examples[task][0],
            golden_payload=examples[task][1],
            source_feedback_id=feedback_id,
            created_by=reviewed_by,
            reviewed_by=reviewed_by,
        )
        for task in requested_tasks
    ]

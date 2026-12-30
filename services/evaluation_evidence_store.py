from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text

from core.tracing import mask_sensitive_text, safe_result_preview
from services.db import engine

_HIGH_IMPACT_INTENTS = {
    "initiate_refund",
    "initiate_return",
    "cancel_item",
    "cancel_order",
    "refund_status",
}
_HIGH_IMPACT_PHRASES = (
    "payment status",
    "payment failed",
    "payment issue",
    "refund status",
    "refund pending",
    "refund completed",
)

_PRESENTATION_FIELDS = (
    "format",
    "title",
    "x_field",
    "y_field",
    "series_field",
    "reason",
)


def is_high_impact_request(user_message: str, intent: str | None) -> bool:
    if intent in _HIGH_IMPACT_INTENTS:
        return True
    normalized_message = user_message.lower()
    return any(phrase in normalized_message for phrase in _HIGH_IMPACT_PHRASES)


def save_request_evidence(
    *,
    request_id: str,
    user_id: str,
    conversation_id: str | None,
    user_message: str,
    final_state: dict[str, Any],
    trace: list[dict[str, Any]] | None = None,
) -> None:
    rows = final_state.get("rows") or []
    presentation = final_state.get("presentation") or {}
    is_high_impact = is_high_impact_request(
        user_message,
        str(final_state.get("intent") or ""),
    )
    evidence = mask_sensitive_text({
        "user_message": user_message,
        "original_message": final_state.get("original_message") or user_message,
        "follow_up_answer": final_state.get("follow_up_answer"),
        "answer": final_state.get("answer"),
        "intent": final_state.get("intent"),
        "confidence": final_state.get("confidence"),
        "status": final_state.get("status"),
        "is_high_impact": is_high_impact,
        "sql": final_state.get("sql"),
        "row_count": len(rows),
        "result_columns": sorted({key for row in rows for key in row}),
        "result_preview": safe_result_preview(rows),
        "presentation": {
            key: presentation[key]
            for key in _PRESENTATION_FIELDS
            if key in presentation
        },
        "approval_request": {
            key: (final_state.get("approval_request") or {})[key]
            for key in ("order_id", "action_type", "status", "reason")
            if key in (final_state.get("approval_request") or {})
        },
        "trace": trace or [],
    })

    with engine.begin() as conn:
        existing = conn.execute(text("""
            SELECT evidence
            FROM ecommerce.agent_request_evidence
            WHERE request_id = :request_id AND user_id = :user_id
        """), {"request_id": request_id, "user_id": user_id}).mappings().first()
        if existing:
            previous_trace = (existing["evidence"] or {}).get("trace") or []
            evidence["trace"] = previous_trace + evidence["trace"]

        row = conn.execute(text("""
            INSERT INTO ecommerce.agent_request_evidence
                (request_id, user_id, conversation_id, evidence, is_high_impact)
            VALUES
                (:request_id, :user_id, :conversation_id, CAST(:evidence AS jsonb), :is_high_impact)
            ON CONFLICT (request_id) DO UPDATE SET
                conversation_id = EXCLUDED.conversation_id,
                evidence = EXCLUDED.evidence,
                is_high_impact = EXCLUDED.is_high_impact
            WHERE ecommerce.agent_request_evidence.user_id = EXCLUDED.user_id
            RETURNING request_id
        """), {
            "request_id": request_id,
            "user_id": user_id,
            "conversation_id": conversation_id,
            "evidence": json.dumps(evidence, default=str),
            "is_high_impact": is_high_impact,
        }).first()
        if not row:
            raise PermissionError("Request evidence belongs to another user")

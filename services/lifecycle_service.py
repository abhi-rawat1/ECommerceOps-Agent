from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text

from core.tracing import safe_result_preview, trace_request_step
from services.approval_service import create_approval_request
from services.db import engine


DELIVERED_RETURN_WINDOW_DAYS = 30
REFUND_AUTO_LIMIT = 100.0


def _trace_lifecycle_query(
    request_id: str | None,
    operation: str,
    sql: Any,
    parameters: dict[str, Any],
    rows: list[dict[str, Any]],
) -> None:
    if request_id:
        trace_request_step("lifecycle_sql_executed", request_id, {
            "operation": operation,
            "sql": str(sql),
            "parameters": parameters,
            "row_count": len(rows),
            "result_preview": safe_result_preview(rows),
        })


def _trace_lifecycle_query_failure(
    request_id: str | None,
    operation: str,
    sql: Any,
    parameters: dict[str, Any],
    exc: Exception,
) -> None:
    if request_id:
        trace_request_step("lifecycle_sql_failed", request_id, {
            "operation": operation,
            "sql": str(sql),
            "parameters": parameters,
            "error_type": type(exc).__name__,
            "error": str(exc)[:500],
        })


def get_customer_cancellation_candidates(
    customer_id: str,
    request_id: str | None = None,
) -> list[dict[str, Any]]:
    sql = text("""
        SELECT o.order_id, o.status, o.total_amount, o.shipping_status
        FROM orders o
        WHERE o.customer_id = :customer_id
          AND LOWER(o.status) IN ('processing', 'shipped')
        ORDER BY o.order_date DESC, o.order_id DESC
    """)
    parameters = {"customer_id": int(customer_id)}
    try:
        with engine.connect() as connection:
            rows = connection.execute(sql, parameters).mappings().all()
    except Exception as exc:
        _trace_lifecycle_query_failure(request_id, "find_cancellable_orders", sql, parameters, exc)
        raise
    result = [dict(row) for row in rows]
    _trace_lifecycle_query(request_id, "find_cancellable_orders", sql, parameters, result)
    return result


def get_order_lifecycle(order_id: str, request_id: str | None = None) -> dict[str, Any]:
    sql = text("""
        SELECT o.order_id, o.status, o.total_amount, o.payment_status,
               o.shipping_status, s.delivered_at, s.shipped_at, s.status AS shipment_status
        FROM orders o
        LEFT JOIN shipments s ON s.order_id = o.order_id
        WHERE o.order_id = :order_id
        ORDER BY s.shipment_id DESC
        LIMIT 1
    """)
    parameters = {"order_id": int(order_id)}
    try:
        with engine.connect() as connection:
            row = connection.execute(sql, parameters).mappings().first()
    except Exception as exc:
        _trace_lifecycle_query_failure(request_id, "read_order_lifecycle", sql, parameters, exc)
        raise
    result = [dict(row)] if row else []
    _trace_lifecycle_query(request_id, "read_order_lifecycle", sql, parameters, result)
    return result[0] if result else {}


def _update_order_status(
    order_id: str,
    status: str,
    shipping_status: str | None = None,
    request_id: str | None = None,
) -> None:
    sql = text("""
        UPDATE orders
        SET status = :status,
            shipping_status = COALESCE(:shipping_status, shipping_status)
        WHERE order_id = :order_id
    """)
    parameters = {
        "order_id": int(order_id),
        "status": status,
        "shipping_status": shipping_status,
    }
    try:
        with engine.begin() as connection:
            result = connection.execute(sql, parameters)
    except Exception as exc:
        _trace_lifecycle_query_failure(request_id, "update_order_status", sql, parameters, exc)
        raise
    if request_id:
        trace_request_step("lifecycle_sql_executed", request_id, {
            "operation": "update_order_status",
            "sql": str(sql),
            "parameters": parameters,
            "rows_affected": result.rowcount,
        })


def process_cancel_or_return(
    order_id: str,
    intent: str,
    reason: str,
    requested_by: str,
    customer_id: str | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    if not order_id and customer_id:
        candidates = get_customer_cancellation_candidates(customer_id, request_id=request_id)
        if not candidates:
            return {
                "status": "no_action_needed",
                "answer": f"Customer {customer_id} has no processing or shipped orders that can be cancelled.",
            }
        if len(candidates) == 1:
            order_id = str(candidates[0]["order_id"])
        else:
            choices = ", ".join(f"{row['order_id']} ({row['status']})" for row in candidates)
            return {
                "status": "awaiting_follow_up",
                "answer": f"Customer {customer_id} has multiple cancellable orders: {choices}. Please provide the exact order ID.",
                "missing_fields": ["order_id"],
            }

    lifecycle = get_order_lifecycle(order_id, request_id=request_id)
    if not lifecycle:
        return {"status": "not_found", "answer": f"Order {order_id} was not found."}

    order_status = str(lifecycle.get("status") or "").lower()
    if order_status in {"refunded", "returned", "cancelled", "canceled"}:
        return {
            "status": "no_action_needed",
            "answer": f"Order {order_id} is already {order_status}; no further cancellation or return action is needed.",
        }

    if order_status == "processing":
        if intent in {"cancel_item", "cancel_order"}:
            _update_order_status(order_id, "cancelled", "cancelled", request_id=request_id)
            return {"status": "action_completed", "answer": f"Order {order_id} was cancelled because it is still processing.", "lifecycle_status": "cancelled"}
        return {
            "status": "no_action_needed",
            "answer": f"Order {order_id} is still processing. It cannot be marked returned until it is shipped and delivered.",
        }

    if order_status == "shipped":
        action_type = "cancel_order" if intent in {"cancel_item", "cancel_order"} else "create_return"
        approval = create_approval_request(order_id, action_type, reason, requested_by)
        if request_id:
            trace_request_step("approval_request_created", request_id, {
                "order_id": order_id,
                "action_type": action_type,
                "status": approval["status"],
            })
        return {
            "status": "awaiting_human_approval",
            "answer": f"Order {order_id} has shipped. Approval is required before cancellation or return.",
            "approval_request": approval,
        }

    if order_status == "delivered":
        delivered_at = lifecycle.get("delivered_at")
        if isinstance(delivered_at, str):
            delivered_at = datetime.fromisoformat(delivered_at)
        within_window = False
        if delivered_at:
            if delivered_at.tzinfo is not None:
                delivered_at = delivered_at.replace(tzinfo=None)
            within_window = (datetime.utcnow() - delivered_at).days <= DELIVERED_RETURN_WINDOW_DAYS
        if within_window:
            _update_order_status(order_id, "returned", "returned", request_id=request_id)
            return {"status": "action_completed", "answer": f"Order {order_id} was changed to returned because it was delivered within the {DELIVERED_RETURN_WINDOW_DAYS}-day window.", "lifecycle_status": "returned"}
        approval = create_approval_request(order_id, "create_return", reason, requested_by)
        if request_id:
            trace_request_step("approval_request_created", request_id, {
                "order_id": order_id,
                "action_type": "create_return",
                "status": approval["status"],
            })
        return {
            "status": "awaiting_human_approval",
            "answer": f"Order {order_id} was delivered beyond the {DELIVERED_RETURN_WINDOW_DAYS}-day return window. Approval is required.",
            "approval_request": approval,
        }

    return {"status": "no_action_needed", "answer": f"No supported action is available for order {order_id} in status '{order_status}'."}


def process_refund(
    order_id: str,
    reason: str,
    requested_by: str,
    request_id: str | None = None,
) -> dict[str, Any]:
    lifecycle = get_order_lifecycle(order_id, request_id=request_id)
    if not lifecycle:
        return {"status": "not_found", "answer": f"Order {order_id} was not found."}

    order_status = str(lifecycle.get("status") or "").lower()
    if order_status in {"refunded", "returned"}:
        if order_status == "refunded":
            return {"status": "no_action_needed", "answer": f"Order {order_id} is already refunded; no further action is needed."}

        amount = float(lifecycle.get("total_amount") or 0)
        if amount < REFUND_AUTO_LIMIT:
            _update_order_status(order_id, "refunded", "refunded", request_id=request_id)
            return {"status": "action_completed", "answer": f"Order {order_id} was refunded because it is returned and its amount (${amount:.2f}) is below $100.", "lifecycle_status": "refunded"}

        approval = create_approval_request(order_id, "refund_order", reason or "Refund requested for a returned order", requested_by)
        if request_id:
            trace_request_step("approval_request_created", request_id, {
                "order_id": order_id,
                "action_type": "refund_order",
                "status": approval["status"],
            })
        return {
            "status": "awaiting_human_approval",
            "answer": f"Order {order_id} is returned and totals ${amount:.2f}. Refund approval is required because the amount is $100 or more.",
            "approval_request": approval,
        }

    return {
        "status": "no_action_needed",
        "answer": f"Refunds can be initiated only after an order is returned. Order {order_id} is currently '{order_status}'.",
    }

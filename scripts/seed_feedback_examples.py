from __future__ import annotations

import json
import hashlib
import uuid

from sqlalchemy import text

from services.db import engine
from services.golden_example_store import _embedding


EXAMPLES = [
    ("intent_detection", "Show order total and shipping status for Order #2", {"intent": "lookup_order", "entities": {"order_id": "2"}, "missing_fields": []}),
    ("intent_detection", "Initiate a refund for order 10021", {"intent": "initiate_refund", "entities": {"order_id": "10021"}, "missing_fields": ["reason"]}),
    ("intent_detection", "Cancel the order for customer 51", {"intent": "cancel_order", "entities": {"customer_id": "51"}, "missing_fields": []}),
    ("intent_detection", "Display total revenue by day for Oct-2026", {"intent": "metric_query", "entities": {"metric_name": "total_revenue", "time_grain": "day"}, "missing_fields": []}),
    ("sql_generation", "Show the last 5 orders for customer 457", {"sql": "SELECT order_id, customer_id, order_date, total_amount, status FROM ecommerce.orders WHERE customer_id = 457 ORDER BY order_date DESC LIMIT 5"}),
    ("sql_generation", "Find products with inventory quantity below 10", {"sql": "SELECT sku, stock_qty, reorder_level FROM ecommerce.inventory WHERE stock_qty < 10 ORDER BY stock_qty LIMIT 100"}),
    ("sql_generation", "Show order 10021 with item details", {"sql": "SELECT o.order_id, o.status, oi.sku, oi.quantity, oi.unit_price FROM ecommerce.orders AS o JOIN ecommerce.order_items AS oi ON o.order_id = oi.order_id WHERE o.order_id = 10021 LIMIT 100"}),
    ("sql_generation", "List refund status for refund 7001", {"sql": "SELECT refund_id, order_id, refund_amount, status, reason FROM ecommerce.refunds WHERE refund_id = 7001 LIMIT 100"}),
    ("sql_execution", "SELECT * FROM ecommerce.orders WHERE order_id = '2' LIMIT 100", {"sql_execution_valid": True, "ast_valid": True, "allowed_tables": True}),
    ("sql_execution", "WITH recent_orders AS (SELECT * FROM ecommerce.orders ORDER BY order_date DESC LIMIT 5) SELECT * FROM recent_orders", {"sql_execution_valid": True, "ast_valid": True, "allowed_tables": True}),
    ("sql_execution", "SELECT o.order_id, SUM(oi.quantity) FROM ecommerce.orders AS o JOIN ecommerce.order_items AS oi ON o.order_id = oi.order_id GROUP BY o.order_id LIMIT 100", {"sql_execution_valid": True, "ast_valid": True, "allowed_tables": True}),
    ("presentation_selection", "Show order total and shipping status for Order #2", {"format": "table", "title": "Order details"}),
    ("presentation_selection", "Display the order count daily trend", {"format": "line_chart", "title": "Order count trend", "x_field": "metric_date", "y_field": "value"}),
    ("presentation_selection", "Compare inventory quantity by SKU", {"format": "bar_chart", "title": "Inventory by SKU", "x_field": "sku", "y_field": "stock_qty"}),
    ("presentation_selection", "Summarize customer order activity", {"format": "summary", "title": "Customer order summary", "summary_text": "The customer has recent order activity.", "bullets": ["Recent orders shown", "Payment and shipping status available"]}),
]


def _example_id(task_type: str, input_text: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"ecommerce-agent:{task_type}:v1:{input_text}"))


def seed():
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public"))
        for task_type, input_text, payload in EXAMPLES:
            vector = _embedding(input_text)
            vector_text = "[" + ",".join(str(value) for value in vector) + "]"
            input_hash = hashlib.sha256(input_text.encode("utf-8")).hexdigest()
            conn.execute(text("""
                INSERT INTO ecommerce.agent_golden_examples
                    (id, task_type, schema_version, is_active, review_status, embedding, input_hash,
                     input_text, golden_payload, created_by, reviewed_by, created_at, updated_at, promoted_at)
                VALUES
                    (:id, :task_type, 'v1', TRUE, 'approved', CAST(:embedding AS public.vector),
                     :input_hash, :input_text, CAST(:payload AS jsonb), 'seed-script',
                     'seed-reviewer', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                ON CONFLICT (id) DO UPDATE SET
                    embedding = EXCLUDED.embedding,
                    input_hash = EXCLUDED.input_hash,
                    golden_payload = EXCLUDED.golden_payload,
                    is_active = TRUE,
                    review_status = 'approved',
                    updated_at = CURRENT_TIMESTAMP
            """), {
                "id": _example_id(task_type, input_text),
                "task_type": task_type,
                "embedding": vector_text,
                "input_hash": input_hash,
                "input_text": input_text,
                "payload": json.dumps(payload),
            })
    print(f"Seeded {len(EXAMPLES)} approved golden feedback examples.")


if __name__ == "__main__":
    seed()

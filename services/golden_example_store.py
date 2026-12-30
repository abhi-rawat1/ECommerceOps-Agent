from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from langchain_openai import OpenAIEmbeddings
from sqlalchemy import text

from config import settings
from services.db import engine


TASK_TYPES = {"intent_detection", "sql_generation", "sql_execution", "presentation_selection"}


def _embedding(text_value: str) -> list[float]:
    input_hash = hashlib.sha256(text_value.encode("utf-8")).hexdigest()
    with engine.connect() as conn:
        row = conn.execute(text("""
            SELECT embedding::text
            FROM ecommerce.agent_embedding_cache
            WHERE input_hash = :input_hash AND embedding_model = :model
        """), {"input_hash": input_hash, "model": settings.embedding_model_name}).mappings().first()
    if row:
        return json.loads(row["embedding"])

    embeddings = OpenAIEmbeddings(
        model=settings.embedding_model_name,
        api_key=settings.openai_api_key,
    )
    vector = embeddings.embed_query(text_value)
    if len(vector) != 1536:
        raise ValueError(
            f"Embedding model '{settings.embedding_model_name}' returned {len(vector)} dimensions; "
            "the feedback vector store requires 1536"
        )
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO ecommerce.agent_embedding_cache (input_hash, embedding_model, embedding)
            VALUES (:input_hash, :model, CAST(:embedding AS public.vector))
            ON CONFLICT (input_hash, embedding_model) DO UPDATE
            SET embedding_model = EXCLUDED.embedding_model,
                embedding = EXCLUDED.embedding
        """), {
            "input_hash": input_hash,
            "model": settings.embedding_model_name,
            "embedding": "[" + ",".join(str(value) for value in vector) + "]",
        })
    return vector


def retrieve_golden_examples(
    task_type: str,
    input_text: str,
    top_k: int = 3,
    min_similarity: float | None = None,
) -> list[dict[str, Any]]:
    if task_type not in TASK_TYPES:
        raise ValueError("Invalid task_type")
    similarity_threshold = (
        settings.golden_example_min_similarity if min_similarity is None else min_similarity
    )
    if not -1.0 <= similarity_threshold <= 1.0:
        raise ValueError("min_similarity must be between -1.0 and 1.0")
    vector = _embedding(input_text)
    vector_text = "[" + ",".join(str(value) for value in vector) + "]"
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT id, task_type, schema_version, input_text, golden_payload,
                   1 - (embedding OPERATOR(public.<=>) CAST(:embedding AS public.vector)) AS similarity
            FROM ecommerce.agent_golden_examples
            WHERE task_type = :task_type
              AND is_active = TRUE
              AND review_status = 'approved'
              AND embedding IS NOT NULL
              AND 1 - (embedding OPERATOR(public.<=>) CAST(:embedding AS public.vector)) >= :min_similarity
            ORDER BY embedding OPERATOR(public.<=>) CAST(:embedding AS public.vector)
            LIMIT :top_k
        """), {
            "task_type": task_type,
            "embedding": vector_text,
            "min_similarity": similarity_threshold,
            "top_k": max(1, min(top_k, 10)),
        }).mappings()
        return [dict(row) for row in rows]


def create_pending_golden_example(
    *,
    task_type: str,
    input_text: str,
    golden_payload: dict[str, Any],
    source_feedback_id: str,
    created_by: str,
    reviewed_by: str,
) -> dict[str, Any]:
    if task_type not in TASK_TYPES:
        raise ValueError("Invalid task_type")
    vector = _embedding(input_text)
    vector_text = "[" + ",".join(str(value) for value in vector) + "]"
    input_hash = hashlib.sha256(input_text.encode("utf-8")).hexdigest()
    example_id = str(uuid.uuid5(
        uuid.NAMESPACE_URL,
        f"ecommerce-agent:{source_feedback_id}:{task_type}:v1:{input_hash}",
    ))
    now = datetime.now(timezone.utc)
    with engine.begin() as conn:
        row = conn.execute(text("""
            INSERT INTO ecommerce.agent_golden_examples
                (id, task_type, source_feedback_id, schema_version, is_active, review_status,
                 embedding, input_hash, input_text, golden_payload, created_by, reviewed_by,
                 review_comments, created_at, updated_at, promoted_at)
            VALUES
                (:id, :task_type, :source_feedback_id, 'v1', TRUE, 'approved',
                 CAST(:embedding AS public.vector), :input_hash, :input_text, CAST(:payload AS jsonb),
                 :created_by, :reviewed_by, 'Approved and promoted by reviewer',
                 :now, :now, :now)
            ON CONFLICT (source_feedback_id, task_type, schema_version, input_hash)
            WHERE source_feedback_id IS NOT NULL
            DO UPDATE SET
                embedding = EXCLUDED.embedding,
                golden_payload = EXCLUDED.golden_payload,
                is_active = TRUE,
                review_status = 'approved',
                reviewed_by = EXCLUDED.reviewed_by,
                updated_at = EXCLUDED.updated_at,
                promoted_at = EXCLUDED.promoted_at
            RETURNING id
        """), {
            "id": example_id,
            "task_type": task_type,
            "source_feedback_id": source_feedback_id,
            "embedding": vector_text,
            "input_hash": input_hash,
            "input_text": input_text,
            "payload": json.dumps(golden_payload, default=str),
            "created_by": created_by,
            "reviewed_by": reviewed_by,
            "now": now,
        }).mappings().one()
    return {"id": row["id"], "task_type": task_type, "review_status": "approved", "is_active": True}

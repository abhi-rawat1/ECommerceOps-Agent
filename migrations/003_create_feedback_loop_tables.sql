CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;

CREATE TABLE IF NOT EXISTS ecommerce.agent_feedback (
    id VARCHAR(255) PRIMARY KEY,
    user_id VARCHAR(255) NOT NULL,
    conversation_id VARCHAR(255),
    request_id VARCHAR(255) NOT NULL,
    trace_id VARCHAR(255),
    rating SMALLINT NOT NULL CHECK (rating IN (-1, 0, 1)),
    category VARCHAR(100),
    comment TEXT,
    correction JSONB NOT NULL DEFAULT '{}'::jsonb,
    intent VARCHAR(100),
    failed_stage VARCHAR(100),
    technical_error JSONB,
    evaluator_status VARCHAR(50) NOT NULL DEFAULT 'pending',
    evaluator_verdict VARCHAR(50),
    evaluator_confidence DOUBLE PRECISION,
    evaluator_reasons JSONB NOT NULL DEFAULT '[]'::jsonb,
    evaluator_details JSONB NOT NULL DEFAULT '{}'::jsonb,
    reviewer_status VARCHAR(50) NOT NULL DEFAULT 'pending',
    reviewer_decision VARCHAR(50),
    reviewed_by VARCHAR(255),
    review_comments TEXT,
    idempotency_key VARCHAR(255),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    reviewed_at TIMESTAMP WITH TIME ZONE,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT (CURRENT_TIMESTAMP + INTERVAL '90 days')
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_agent_feedback_user_request_key
    ON ecommerce.agent_feedback(user_id, request_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_agent_feedback_review
    ON ecommerce.agent_feedback(reviewer_status, evaluator_status, created_at);
CREATE INDEX IF NOT EXISTS idx_agent_feedback_request
    ON ecommerce.agent_feedback(request_id);
CREATE INDEX IF NOT EXISTS idx_agent_feedback_expiry
    ON ecommerce.agent_feedback(expires_at);

CREATE TABLE IF NOT EXISTS ecommerce.agent_evaluator_jobs (
    id VARCHAR(255) PRIMARY KEY,
    feedback_id VARCHAR(255) NOT NULL,
    job_type VARCHAR(50) NOT NULL DEFAULT 'llm_judge',
    status VARCHAR(50) NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 5,
    available_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMP WITH TIME ZONE,
    completed_at TIMESTAMP WITH TIME ZONE,
    last_error TEXT,
    result JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (feedback_id) REFERENCES ecommerce.agent_feedback(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_agent_evaluator_jobs_queue
    ON ecommerce.agent_evaluator_jobs(status, available_at, created_at);

CREATE TABLE IF NOT EXISTS ecommerce.agent_embedding_cache (
    input_hash VARCHAR(64) PRIMARY KEY,
    embedding_model VARCHAR(255) NOT NULL,
    embedding public.VECTOR(1536) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

ALTER TABLE ecommerce.agent_embedding_cache
    DROP CONSTRAINT IF EXISTS agent_embedding_cache_pkey;
ALTER TABLE ecommerce.agent_embedding_cache
    ADD CONSTRAINT agent_embedding_cache_pkey PRIMARY KEY (input_hash, embedding_model);

CREATE TABLE IF NOT EXISTS ecommerce.agent_golden_examples (
    id VARCHAR(255) PRIMARY KEY,
    task_type VARCHAR(100) NOT NULL CHECK (
        task_type IN ('intent_detection', 'sql_generation', 'sql_execution', 'presentation_selection')
    ),
    source_feedback_id VARCHAR(255),
    schema_version VARCHAR(100) NOT NULL DEFAULT 'v1',
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    review_status VARCHAR(50) NOT NULL DEFAULT 'pending_review',
    embedding public.VECTOR(1536),
    input_hash VARCHAR(64),
    input_text TEXT NOT NULL,
    golden_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_by VARCHAR(255),
    reviewed_by VARCHAR(255),
    review_comments TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    promoted_at TIMESTAMP WITH TIME ZONE,
    FOREIGN KEY (source_feedback_id) REFERENCES ecommerce.agent_feedback(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_agent_golden_examples_task
    ON ecommerce.agent_golden_examples(task_type, is_active, review_status, schema_version);

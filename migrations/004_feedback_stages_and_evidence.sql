ALTER TABLE ecommerce.agent_feedback
    ADD COLUMN IF NOT EXISTS reported_stages JSONB NOT NULL DEFAULT '[]'::jsonb;

ALTER TABLE ecommerce.agent_feedback
    ADD COLUMN IF NOT EXISTS evaluator_failed_stages JSONB NOT NULL DEFAULT '[]'::jsonb;

CREATE UNIQUE INDEX IF NOT EXISTS uq_agent_golden_feedback_task_input
    ON ecommerce.agent_golden_examples(source_feedback_id, task_type, schema_version, input_hash)
    WHERE source_feedback_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS ecommerce.agent_request_evidence (
    request_id VARCHAR(255) PRIMARY KEY,
    user_id VARCHAR(255) NOT NULL,
    conversation_id VARCHAR(255),
    evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT (CURRENT_TIMESTAMP + INTERVAL '90 days')
);

CREATE INDEX IF NOT EXISTS idx_agent_request_evidence_owner
    ON ecommerce.agent_request_evidence(user_id, expires_at);

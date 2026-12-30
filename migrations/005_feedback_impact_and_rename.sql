DO $migration$
BEGIN
    IF to_regclass('ecommerce.feedback') IS NULL
       AND to_regclass('ecommerce.agent_feedback') IS NOT NULL THEN
        ALTER TABLE ecommerce.agent_feedback RENAME TO feedback;
    END IF;
END
$migration$;

ALTER TABLE ecommerce.feedback
    ADD COLUMN IF NOT EXISTS is_high_impact BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE ecommerce.feedback
    ADD COLUMN IF NOT EXISTS needs_admin_review BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE ecommerce.agent_request_evidence
    ADD COLUMN IF NOT EXISTS is_high_impact BOOLEAN NOT NULL DEFAULT FALSE;

UPDATE ecommerce.agent_request_evidence
SET is_high_impact =
    COALESCE(evidence->>'intent', '') IN (
        'initiate_refund', 'initiate_return', 'cancel_item', 'cancel_order', 'refund_status'
    )
    OR LOWER(COALESCE(evidence->>'user_message', '')) ~
        '(payment status|payment failed|payment issue|refund status|refund pending|refund completed)';

UPDATE ecommerce.feedback AS f
SET is_high_impact = e.is_high_impact
FROM ecommerce.agent_request_evidence AS e
WHERE e.request_id = f.request_id AND e.user_id = f.user_id;

CREATE INDEX IF NOT EXISTS idx_feedback_review_priority
    ON ecommerce.feedback(needs_admin_review, is_high_impact, created_at);

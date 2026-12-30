import os

import pytest

from core.guardrails import validate_sql_query
from services.approval_service import create_approval_request, update_approval_status
from services.auth_service import authenticate_support_agent


def test_block_destructive_sql():
    result = validate_sql_query("DELETE FROM orders WHERE order_id = 1")
    assert result.allowed is False
    assert "forbidden" in result.reason.lower()


def test_allow_read_only_sql():
    result = validate_sql_query("SELECT * FROM orders WHERE order_id = 10021 LIMIT 5")
    assert result.allowed is True


def test_reject_unknown_table():
    result = validate_sql_query("SELECT * FROM forbidden_table LIMIT 5")
    assert result.allowed is False


def test_approval_status_change_round_trip():
    request = create_approval_request("10021", "refund_order", "Damaged item", "support-agent")
    updated = update_approval_status(request["request_id"], "approved", "ops-manager", "Approved after review")
    assert updated["status"] == "approved"
    assert updated["approved_by"] == "ops-manager"
    assert updated["comments"] == "Approved after review"


def test_authentication_for_support_agents():
    user = authenticate_support_agent("ops_manager", "ops123")
    assert user["username"] == "ops_manager"
    assert user["role"] == "operations_manager"
    assert "token" in user


def test_allow_read_only_cte_query():
    result = validate_sql_query("WITH recent AS (SELECT * FROM orders LIMIT 5) SELECT * FROM recent")
    assert result.allowed is True


def test_block_multiple_statement_with_mutation():
    result = validate_sql_query("SELECT * FROM orders; DELETE FROM orders")
    assert result.allowed is False


def test_block_drop_statement():
    result = validate_sql_query("DROP TABLE orders")
    assert result.allowed is False


@pytest.mark.skipif(not os.getenv("OPENAI_API_KEY"), reason="Requires OPENAI_API_KEY")
def test_llm_detects_order_status_lookup_with_hash_order_number():
    from core.guardrails import detect_support_intent

    decision = detect_support_intent("show order total, payment status, and shipping status for Order #2")
    assert decision.intent == "lookup_order"
    assert decision.entities.get("order_id") == "2"
    assert decision.approval_required is False


def test_semantic_metric_loader_uses_yaml_definitions():
    from services.metrics_service import find_semantic_metric

    metric = find_semantic_metric("total revenue")
    assert metric is not None
    assert metric["name"] == "total_revenue"
    assert metric["type"] == "sum"


def test_dynamic_metric_compiler_accepts_extracted_parameters():
    from services.dynamic_metric_compiler import ModularSemanticCompiler, METRIC_MODEL_PATH

    compiler = ModularSemanticCompiler(METRIC_MODEL_PATH)
    sql = compiler.build_sql(
        requested_metrics=["total_revenue"],
        grain="month",
        start_date="2026-10-01",
        end_date="2026-10-31",
        slice_by="region",
        filters=[{"column": "payment_status", "operator": "=", "value": "completed"}],
    )
    assert "DATE_TRUNC('month'" in sql
    assert "2026-10-01" in sql
    assert "2026-10-31" in sql
    assert "region" in sql
    assert "payment_status" in sql


def test_dynamic_metric_compiler_accepts_week_grain_and_date_range():
    from services.dynamic_metric_compiler import ModularSemanticCompiler, METRIC_MODEL_PATH

    compiler = ModularSemanticCompiler(METRIC_MODEL_PATH)
    sql = compiler.build_sql(
        requested_metrics=["total_revenue"],
        grain="week",
        start_date="2026-09-01",
        end_date="2026-09-30",
    )
    assert "DATE_TRUNC('week'" in sql
    assert "2026-09-01" in sql
    assert "2026-09-30" in sql


def test_unknown_semantic_metric_falls_back_to_general_query():
    from services.metrics_service import find_semantic_metric

    assert find_semantic_metric("customer_lifetime_value") is None


def test_presentation_decision_model_accepts_supported_formats():
    from services.query_result_service import PresentationDecision

    decision = PresentationDecision(format="line_chart", title="Revenue trend", x_field="month", y_field="revenue")
    assert decision.format == "line_chart"


@pytest.mark.skipif(not os.getenv("OPENAI_API_KEY") or not os.getenv("POSTGRES_URL"), reason="Requires live database and OPENAI_API_KEY")
def test_follow_up_resume_merges_original_entities():
    from workflows.support_workflow import resume_support_request

    pending = {
        "original_message": "Initiate a refund",
        "request_id": "test-request-1",
        "approved_action": False,
        "intent": "initiate_refund",
        "entities": {},
        "missing_fields": ["order_id"],
    }

    result = resume_support_request("Order 10021", pending, user_id="test-user", session_id="test-session")
    response = result["response"]
    assert response["intent"] == "initiate_refund"
    assert "10021" in str(response.get("answer", "")) or "10021" in str(response.get("approval_request", {})) or response["status"] in {"no_action_needed", "awaiting_human_approval", "action_completed"}


@pytest.mark.skipif(not os.getenv("OPENAI_API_KEY") or not os.getenv("POSTGRES_URL"), reason="Requires live database and OPENAI_API_KEY")
def test_customer_cancellation_requests_open_order_selection():
    from workflows.support_workflow import process_support_request

    result = process_support_request("Cancel the order for Customer 51", user_id="test-user", session_id="test-session")
    response = result["response"]
    assert response["status"] == "awaiting_follow_up"
    assert response["pending_state"] is not None
    assert "2096" in response["answer"] or "2167" in response["answer"]


@pytest.mark.skipif(not os.getenv("OPENAI_API_KEY") or not os.getenv("POSTGRES_URL"), reason="Requires live database and OPENAI_API_KEY")
def test_resume_customer_cancellation_with_selected_shipped_order():
    from workflows.support_workflow import process_support_request, resume_support_request

    initial = process_support_request("Cancel the order for Customer 51", user_id="test-user", session_id="test-session")
    pending = initial["response"]["pending_state"]
    assert pending is not None

    resumed = resume_support_request("2096", pending, user_id="test-user", session_id="test-session")
    response = resumed["response"]
    assert response["status"] == "awaiting_human_approval"
    assert response["approval_request"] is not None


def test_presentation_model_accepts_stacked_chart_format():
    from services.query_result_service import PresentationDecision

    decision = PresentationDecision(
        format="stacked_bar_chart",
        title="Daily revenue by region",
        x_field="metric_date",
        y_field="value",
        series_field="dimension_value",
    )
    assert decision.format == "stacked_bar_chart"
    assert decision.series_field == "dimension_value"


def test_presentation_model_accepts_summary_content():
    from services.query_result_service import PresentationDecision

    decision = PresentationDecision(
        format="summary",
        title="Customer order summary",
        summary_text="The customer has several active and completed orders.",
        bullets=["2 shipped orders", "1 delivered order", "1 returned order"],
    )
    assert decision.format == "summary"
    assert len(decision.bullets) == 3


def test_metric_intent_without_metric_name_falls_back_to_general_query():
    from core.guardrails import IntentDecision, _validate_metric_intent_decision

    decision = IntentDecision(intent="metric_query", confidence=0.9, entities={}, metric_name=None)
    validated = _validate_metric_intent_decision(decision)
    assert validated.intent == "general_query"
    assert validated.metric_name is None


def test_metric_intent_with_canonical_metric_name_is_preserved():
    from core.guardrails import IntentDecision, _validate_metric_intent_decision

    decision = IntentDecision(
        intent="metric_query",
        confidence=0.95,
        entities={"metric_name": "total_revenue"},
        metric_name="total_revenue",
    )
    validated = _validate_metric_intent_decision(decision)
    assert validated.intent == "metric_query"
    assert validated.metric_name == "total_revenue"
    assert validated.entities["metric_name"] == "total_revenue"


def test_general_intent_with_valid_catalog_metric_is_promoted():
    from core.guardrails import IntentDecision, _validate_metric_intent_decision

    decision = IntentDecision(
        intent="general_query",
        confidence=0.92,
        entities={"metric_name": "refund_resolution_time_days"},
        metric_name="refund resolution time days",
    )
    validated = _validate_metric_intent_decision(decision)
    assert validated.intent == "metric_query"
    assert validated.metric_name == "refund_resolution_time_days"


def test_feedback_loop_task_types_are_exact():
    from services.golden_example_store import TASK_TYPES

    assert TASK_TYPES == {
        "intent_detection",
        "sql_generation",
        "sql_execution",
        "presentation_selection",
    }


def test_golden_seed_ids_are_stable_and_task_scoped():
    from scripts.seed_feedback_examples import _example_id

    assert _example_id("intent_detection", "same question") == _example_id("intent_detection", "same question")
    assert _example_id("intent_detection", "same question") != _example_id("sql_generation", "same question")


def test_database_loader_separates_schema_ddl_from_sample_rows():
    from scripts.load_ecommerce_data import schema_ddl_only

    ddl = schema_ddl_only(
        "CREATE TABLE ecommerce.customers (customer_id integer);\n"
        "INSERT INTO ecommerce.customers VALUES (1);"
    )
    assert "CREATE TABLE" in ddl
    assert "INSERT INTO" not in ddl


def test_feedback_rating_validation():
    from services.feedback_service import submit_feedback

    try:
        submit_feedback(
            user_id="test-user",
            conversation_id=None,
            request_id="test-request",
            trace_id=None,
            rating=2,
        )
    except ValueError as exc:
        assert "rating" in str(exc)
    else:
        raise AssertionError("rating=2 should be rejected")


def test_feedback_api_keeps_corrections_for_admin_review_only():
    from api import FeedbackRequest

    payload = FeedbackRequest(
        request_id="req-1",
        rating=-1,
        category="wrong_sql",
        failed_stages=["sql_generation", "sql_execution"],
    )
    assert payload.rating == -1
    assert payload.failed_stages == ["sql_generation", "sql_execution"]


def test_feedback_review_accepts_admin_authored_correction():
    from api import FeedbackReviewRequest

    payload = FeedbackReviewRequest(
        reviewer_status="approved",
        reviewer_decision="promote",
        correction={"correct_intent": "lookup_order", "correct_sql": "SELECT 1"},
    )
    assert payload.correction.correct_intent == "lookup_order"
    assert payload.correction.correct_sql == "SELECT 1"


def test_feedback_review_supports_approval_without_promotion():
    from api import FeedbackReviewRequest

    payload = FeedbackReviewRequest(
        reviewer_status="approved",
        reviewer_decision="approve",
    )
    assert payload.reviewer_decision == "approve"


def test_request_trace_collects_only_matching_events(monkeypatch):
    from core import tracing

    monkeypatch.setattr(
        tracing,
        "write_audit_event",
        lambda name, payload, request_id=None: {
            "event_type": name,
            "request_id": request_id,
            "payload": payload,
        },
    )
    with tracing.collect_request_trace("trace-1") as events:
        tracing.trace_request_step("sql_execution_completed", "trace-1", {"sql": "SELECT 1"})
        tracing.trace_request_step("other_request_event", "trace-2", {"sql": "SELECT 2"})
    assert [event["request_id"] for event in events] == ["trace-1"]
    assert events[0]["payload"]["sql"] == "SELECT 1"


def test_safe_result_preview_is_bounded_and_excludes_sensitive_columns():
    from core.tracing import safe_result_preview

    rows = [
        {"order_id": 1, "status": "shipped", "email": "customer@example.com"},
        {"order_id": 2, "status": "processing"},
    ]
    preview = safe_result_preview(rows, limit=1)
    assert len(preview) == 1
    assert preview[0] == {"order_id": 1, "status": "shipped"}


def test_judge_receives_trace_sql_and_lifecycle_evidence(monkeypatch):
    import json
    from scripts import run_feedback_evaluator

    class FakeJudge:
        def with_structured_output(self, *_args, **_kwargs):
            return self

        def invoke(self, messages):
            payload = json.loads(messages[1][1])
            assert payload["response_evidence"]["trace"][0]["payload"]["sql"] == "SELECT status FROM orders"
            assert "Lifecycle policy implemented by the workflow" in messages[0][1]
            return run_feedback_evaluator.JudgeDecision(verdict="pass", confidence=0.95)

    monkeypatch.setattr(run_feedback_evaluator, "ChatOpenAI", lambda **_kwargs: FakeJudge())
    monkeypatch.setattr(run_feedback_evaluator, "retrieve_golden_examples", lambda *_args, **_kwargs: [])
    job = {
        "request_id": "request-1",
        "response_evidence": {
            "user_message": "Cancel order 47",
            "original_message": "Cancel order 47",
            "intent": "cancel_order",
            "status": "awaiting_human_approval",
            "answer": "Order 47 has shipped. Approval is required before cancellation.",
            "trace": [{
                "event_type": "lifecycle_sql_executed",
                "payload": {
                    "sql": "SELECT status FROM orders",
                    "result_preview": [{"status": "shipped"}],
                },
            }],
        },
    }

    decision = run_feedback_evaluator.evaluate(job)
    assert decision.verdict == "pass"
    assert job["similar_golden_examples"]["sql_execution"] == []


def test_feedback_api_rejects_non_workflow_category():
    from pydantic import ValidationError
    from api import FeedbackRequest

    with pytest.raises(ValidationError):
        FeedbackRequest(request_id="req-1", rating=-1, category="sql")


def test_judge_returns_multiple_stages():
    from scripts.run_feedback_evaluator import JudgeDecision

    decision = JudgeDecision(
        verdict="fail",
        confidence=0.9,
        failed_stages=["sql_generation", "presentation_selection"],
        reasons=["Generated query and selected display were both inappropriate."],
    )
    assert decision.failed_stages == ["sql_generation", "presentation_selection"]


def test_admin_review_escalation_uses_impact_verdict_and_confidence(monkeypatch):
    from types import SimpleNamespace
    from scripts import run_feedback_evaluator

    monkeypatch.setattr(
        run_feedback_evaluator, "settings", SimpleNamespace(judge_confidence_threshold=0.9)
    )
    confident_pass = run_feedback_evaluator.JudgeDecision(verdict="pass", confidence=0.9)
    low_confidence_pass = run_feedback_evaluator.JudgeDecision(verdict="pass", confidence=0.89)
    failed = run_feedback_evaluator.JudgeDecision(verdict="fail", confidence=0.99)
    assert not run_feedback_evaluator.needs_admin_review(False, confident_pass)
    assert run_feedback_evaluator.needs_admin_review(False, low_confidence_pass)
    assert run_feedback_evaluator.needs_admin_review(False, failed)
    assert run_feedback_evaluator.needs_admin_review(True, confident_pass)


def test_judge_does_not_claim_response_validity_without_server_evidence():
    from scripts.run_feedback_evaluator import evaluate

    decision = evaluate({"request_id": "request-without-evidence"})
    assert decision.verdict == "uncertain"
    assert decision.confidence == 0.0


def test_promotion_requires_explicit_promote_decision(monkeypatch):
    from services import feedback_service

    monkeypatch.setattr(
        feedback_service,
        "get_feedback",
        lambda feedback_id: {"reviewer_status": "approved", "reviewer_decision": "needs_follow_up"},
    )
    with pytest.raises(PermissionError, match="explicitly approved"):
        feedback_service.promote_feedback_examples(
            "feedback-1",
            task_types=["intent_detection"],
            reviewed_by="ops",
        )


def test_feedback_positive_sample_is_deterministic(monkeypatch):
    from types import SimpleNamespace
    from services import feedback_service

    monkeypatch.setattr(
        feedback_service, "settings", SimpleNamespace(high_impact_positive_sample_rate=1.0)
    )
    assert feedback_service._sample_high_impact_positive("request-1")
    assert feedback_service._sample_high_impact_positive("request-1")
    monkeypatch.setattr(
        feedback_service, "settings", SimpleNamespace(high_impact_positive_sample_rate=0.0)
    )
    assert not feedback_service._sample_high_impact_positive("request-1")


def test_high_impact_derivation_covers_lifecycle_and_payment_status():
    from services.evaluation_evidence_store import is_high_impact_request

    assert is_high_impact_request("Please process this", "initiate_refund")
    assert is_high_impact_request("What is my payment status?", "general_query")
    assert not is_high_impact_request("Show recent order history", "lookup_customer_orders")

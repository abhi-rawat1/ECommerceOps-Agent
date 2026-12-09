# Roadmap

This roadmap is ordered from production readiness through product expansion. Priorities
reflect dependencies and operational risk, not a fixed release date.

- **P0 - Release blockers:** required before a pilot or any production deployment.
- **P1 - Near-term product:** improves reliability, usability, and operator feedback.
- **P2 - Scale and governance:** adds enterprise controls and operating-model capabilities.
- **P3 - Strategic platform:** enables broader providers, automation, and analytics.

## Key Features
- **LLM Evaluation**
- **Feedback Loop Integration**
- **Multi-Cloud Cross-platform setup and Deployment**
- **Re-invent User Interface**
- **Build Skills for ECommerce Operation and Safe Agentic System - Implementation**
- **MCP or tool-provider integrations**
- **Strengthen streaming observability Using LangFuse**

## 0-3 months: Production readiness

Complete these items before exposing the platform to real customer or transaction data.

### P0

- **Replace demo authentication and enforce production secrets**
  - Add password hashing.
  - Require a strong, rotated JWT secret outside development.
  - Disable demo account seeding outside disposable environments.
- **Harden approval and audit persistence**
  - Keep approvals, decisions, and audit events in structured database tables.
  - Add append-only or immutable audit export, retention, and access controls.
  - Preserve the evidence and decision trail for every controlled action.
- **Make workflow execution reliable**
  - Add retries with bounded backoff for transient failures.
  - Define idempotency keys for cancellations, returns, refunds, and inventory updates.
  - Prevent duplicate actions when a request is resumed or retried.
- **Add continuous validation and isolated test infrastructure**
  - Run unit and integration tests in CI.
  - Use isolated databases and deterministic fixtures.
  - Add secret, dependency, container, and code security scanning.
  - Add route authorization and guardrail regression coverage.
- **Document and validate the public repository**
  - Remove demo credentials and sensitive operational data.
  - Verify the secret-scanning baseline and public deployment guidance.

## 3-6 months: Evaluation and operator experience

Build on the hardened base by measuring agent quality and reducing operator friction.

### P1

- **Establish an LLM evaluation program**
  - Create representative query, SQL, action-routing, and follow-up datasets.
  - Track intent accuracy, SQL safety, task completion, latency, cost, and groundedness.
  - Gate model and prompt changes with automated quality thresholds.
- **Add structured feedback**
  - Capture operator ratings and corrections for answers and approvals.
  - Record feedback with trace and request identifiers.
  - Use reviewed feedback to improve prompts and evaluation datasets.
- **Modernize the operator interface**
  - Improve workflow status, approval history, and audit navigation.
  - Add clearer confirmation, rejection, and follow-up states.
  - Preserve a role-aware experience across support and administration dashboards.
- **Create safe e-commerce operation skills**
  - Standardize reusable prompts and workflow skills for inventory, orders, returns,
    refunds, and customer-history tasks.
  - Keep policy checks and human approval outside skill implementations.
- **Add MCP and tool-provider integrations**
  - Define a versioned tool contract and scoped credentials.
  - Support external systems through explicit allowlists and action policies.
  - Add provider health checks and observable tool execution.
- **Validate cross-platform deployment**
  - Test Linux and Windows local setups.
  - Add repeatable staging and production deployment checks.
  - Publish capacity, backup, restore, and rollback procedures.

## 6-12 months: Enterprise scale

These capabilities depend on reliable persistence, audit, CI, and deployment foundations.

### P2

- **Integrate enterprise identity**
  - Support SSO, OAuth/OIDC, and organization-managed identity.
  - Replace local RBAC-only authorization with fine-grained policy checks.
  - Apply organization and resource-level permissions consistently to UI and API routes.
- **Expand approval governance**
  - Add configurable approval roles and action limits.
  - Support escalation, timeout, and delegation policies.
  - Verify approvals in the execution path, not only at request creation.
- **Support multi-tenancy**
  - Isolate tenants by identity, database scope, configuration, and audit partition.
  - Prevent cross-tenant retrieval and action execution.
  - Add tenant-aware reporting and operational controls.
- **Move external actions to background processing**
  - Use queued, resumable jobs for commerce, payment, refund, and fulfillment providers.
  - Surface job status, retries, failures, and operator-visible dead-letter handling.
- **Strengthen streaming observability**
  - Stream workflow traces and progress into approved observability backends.
  - Add real-time operational alerts for failures, unsafe attempts, and approval delays.

## 12+ months: Platform and intelligence

These initiatives should be delivered as independently versioned capabilities.

### P3

- **Add policy-driven multi-agent orchestration**
  - Coordinate specialized agents under explicit budgets and policy constraints.
  - Require deterministic handoffs and auditable intermediate decisions.
- **Build operational risk models**
  - Add explainable signals for fraud, inventory risk, and refund abuse.
  - Keep model recommendations advisory unless a separate policy approves execution.
- **Add pluggable commerce and warehouse providers**
  - Separate provider contracts from workflows and persistence.
  - Provide sandbox implementations and compatibility tests.
- **Package a production plugin and deployment model**
  - Publish supported provider interfaces and configuration schemas.
  - Provide deployment templates with upgrade, rollback, and compatibility guidance.

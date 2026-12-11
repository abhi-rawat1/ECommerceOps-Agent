---
name: guardrailed-ecommerce-operations-agent-builder
description: Use when the user asks to design, build, or review a guardrailed e-commerce operations agent covering orders, inventory, fulfillment, returns, refunds, customer support, deterministic business workflows, LLM tools, safety harnesses, or human-in-the-loop approvals. Use for agent guardrails, policy enforcement, and auditable business actions.
license: Apache-2.0
---

# Guardrailed E-commerce Operations Agent Builder

Build end-to-end e-commerce operations systems in which explicit business rules govern order and inventory outcomes, and agent models assist without becoming the authority for access or action. This skill covers both the commerce domain and the safe agentic workflow around it.

This skill guides software design and implementation. It does not connect to a store or perform live customer, payment, refund, inventory, fulfillment, or other business actions.

## Use this skill for

- Building or improving e-commerce support and operations agents.
- Modeling orders, customers, products, inventory, shipments, returns, refunds, and operational metrics.
- Defining deterministic lifecycle rules for cancellations, returns, refunds, fulfillment, and stock changes.
- Designing LLM workflow routing, typed tools, SQL guardrails, policy checks, and human-in-the-loop (HITL) approvals.
- Integrating commerce, payment, warehouse, shipping, or customer-support providers.
- Reviewing an existing system for unsafe state transitions, authorization gaps, approval bypasses, or weak auditability.

## Workflow

### 1. Discover the business, project, and trust boundaries

1. Read the relevant source code, workflow graphs, tools, tests, documentation, configuration, and database migrations before proposing changes.
2. Identify the existing framework, persistence layer, API contracts, provider interfaces, authentication, authorization, and test conventions. Follow the user's stack rather than assuming one.
3. Identify the actor, requested outcome, affected entities, current state, business policy, and whether each operation is read-only, advisory, or state-changing.
4. Treat user text, retrieved documents, imported records, provider responses, client-supplied state, and model output as untrusted input.
5. Separate confirmed requirements from assumptions. Ask a focused question if a missing policy affects money, eligibility, inventory, identity, approval authority, or an irreversible action. Never invent business thresholds or permissions.

### 2. Define deterministic commerce behavior

For each business operation, specify:

- Preconditions, eligible source states, required identifiers, and evidence.
- The authoritative source of data and the policy owner.
- The exact state transition and side effects.
- Whether a human decision is required, who may make it, and any separation-of-duties rule.
- Idempotency, concurrency, retries, expiry, cancellation, and duplicate-request behavior.
- Provider failure, timeout, partial completion, and reconciliation behavior.
- The minimal audit facts to retain, with personal and payment data minimized.

Represent lifecycle behavior as an explicit transition table or equivalent deterministic rules. For example:

| Operation | Source state | Preconditions | Outcome | Decision path |
|---|---|---|---|---|
| Cancel order | `processing` | Order exists; cancellation policy allows it | `cancelled` or `cancellation_pending` | Follow the configured policy |
| Return order | `delivered` | Delivery and return-window rules are satisfied | `return_requested` or `returned` | Apply configured eligibility and review |
| Refund | `returned` | Amount and payment state are verified | `refund_pending` or `refunded` | Use an authorized decision when required |

These are illustrative states, not universal policy. Make eligibility, thresholds, approval rules, and state transitions explicit and configurable.

### 3. Separate model interpretation from authority

- Use the model for bounded intent classification, entity extraction, summarization, and typed action proposals.
- Validate model output against strict schemas, supported action enums, size limits, identifiers, and domain preconditions.
- Enforce authentication, authorization, tenant/store scope, and business policy in trusted application code at every execution boundary.
- A model proposal, prompt instruction, tool result, user claim, or client-supplied `approved=true` is never proof of permission or approval.
- Never let a model directly execute arbitrary shell commands, unrestricted SQL, or unrestricted provider API requests.
- Expose narrow, typed tools with least-privilege credentials; do not give an agent generic administrative capabilities.

### 4. Implement safe reads, actions, and HITL approvals

**Read operations**

- Prefer predefined queries, semantic metrics, or narrow read tools over open-ended SQL.
- If natural-language SQL is needed, parse it with a dialect-aware parser; allow only read-only statement types and explicitly allowlisted tables and columns.
- Use read-only database credentials, tenant/store row scoping, query timeouts, and result limits independently of model instructions.
- Reject malformed, ambiguous, or out-of-scope requests. Do not silently broaden access or fabricate results.

**Consequential operations**

1. Convert the request into a typed proposal; do not execute it.
2. Load authoritative records and verify the caller, scope, current state, evidence, and applicable policy.
3. Persist a proposal bound to the exact action, target, arguments, requester, policy version, and evidence.
4. If policy requires human approval, stop in a durable pending state and clearly report that the action has not run.
5. Authenticate the approver independently; verify role, scope, separation of duties, and that the approval remains valid.
6. Before execution, re-read current state and revalidate the exact approved payload against current policy. Any change to the action or arguments requires a new decision.
7. Execute with idempotency and concurrency controls. Persist the verified provider result and final status.
8. Record a minimal audit event for the proposal, policy decision, approval, execution, and outcome.

Approval is required when the configured business policy says so; an approval record alone does not grant authorization. If required identity, scope, policy, evidence, or approval cannot be verified, fail closed. Define legal status transitions such as `pending`, `approved`, `rejected`, `cancelled`, `executing`, `completed`, `failed`, and `needs_reconciliation` as appropriate.

### 5. Design integrations and persistence

- Keep business rules in deterministic domain/service code, not only in prompts or UI logic.
- Use typed request/response contracts and validate identifiers, quantities, currency, dates, and state changes at trust boundaries.
- Use parameterized database operations and tenant/store scoping for every read and write.
- Separate provider adapters from domain workflows; normalize provider-specific statuses and errors at the adapter boundary.
- Model asynchronous provider actions as durable jobs/events with observable progress; never report success until the outcome is verified.
- Use bounded retries only for safe transient failures. Avoid blind retries of non-idempotent actions; reconcile ambiguous outcomes.
- Keep PII, credentials, raw payment data, and authorization decisions out of prompts and long-term memory. Minimize and redact sensitive logs and audit payloads.

### 6. Implement in small, verifiable slices

1. Make the smallest change that delivers the requested operation.
2. Preserve existing API and data behavior unless a deliberate migration is required.
3. Keep side effects behind explicit service interfaces; avoid hidden writes in read paths.
4. Make errors visible and actionable. Never turn unknown provider outcomes into success-shaped responses.
5. Document policy choices, configuration, operator-visible statuses, and recovery procedures.

### 7. Verify business rules and safety controls

Add focused tests for the relevant cases:

- Eligible, ineligible, unknown, and stale order/inventory states.
- Missing, malformed, conflicting, or cross-tenant identifiers.
- Policy boundaries such as return-window edges, quantity limits, and currency precision.
- Unauthorized reads/actions/approvals and attempted tenant or store crossover.
- Model output or prompt injection attempting to bypass schema validation, policy, tool scope, or approval.
- Approval bound to exact arguments; edits, expiry, revocation, or changed source state prevent execution.
- Duplicate requests, retries, concurrent updates, timeouts, and partial provider failures.
- SQL mutations, multiple statements, disallowed relations, and out-of-scope rows.
- Audit and memory redaction, retention, and identity/tenant isolation.

Run focused tests first, then the project's documented suite when feasible. Report exact commands and results. Do not claim a provider integration, business rule, or security control is verified unless it was tested.

## Expected output

For implementation or review work, deliver:

1. The requested business behavior, trust boundaries, and policy assumptions.
2. Deterministic lifecycle rules and the proposal/approval/execution path where applicable.
3. The implementation and directly related tests/documentation.
4. Validation commands and their results.
5. Unresolved policy decisions, residual risks, and production/provider checks still required.

For design-only work, provide the behavior contract, architecture, failure handling, and phased implementation plan instead of claiming code changes.

## Safety boundaries

- Never perform a live financial, customer-impacting, inventory, or fulfillment action as part of design or development work.
- Never infer eligibility, authorization, approval, refund limits, or inventory policy from a model response.
- Never trust client-only pending state, model memory, or tool output as authorization evidence.
- Treat provider payloads, user messages, retrieved documents, and model-generated values as untrusted.
- Do not log secrets, authentication tokens, full payment data, or unnecessary personal data.
- If policy conflicts or required evidence is unavailable, stop before mutation and explain what must be resolved.

See [examples.md](examples.md) for sample requests and expected deliverables.

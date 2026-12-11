# Examples

## Build a returns and approval workflow

**Request**

> Build a return-request flow for my commerce service. Use our existing order model, respect our configured return window, and require an operator to approve the refund before any payment-provider call.

**Expected deliverable**

- Inspect the order model, lifecycle implementation, authentication/authorization boundary, provider interface, persistence, and tests.
- Confirm what starts and ends the return window if the existing policy is ambiguous.
- Define eligible order states and transitions without inventing policy.
- Implement a validated, idempotent proposal and durable approval record. Do not call the payment provider while approval is pending.
- Revalidate the approved amount, order state, caller/approver permissions, and exact payload immediately before a single execution.
- Add tests for an eligible request, an expired window, an ineligible state, edited approval arguments, duplicate submission, missing order, and provider timeout.
- Report changed files, exact test results, and any live-provider validation still needed.

## Review an agent tool boundary

**Request**

> Check whether my support agent can execute write queries or bypass approval when an order cancellation is requested.

**Expected deliverable**

- Trace reachable workflow routes through model output, typed tools, API authorization, business policy, approval storage, database/provider effects, and audit records.
- Verify controls in executable code and tests; do not treat prompt instructions or diagrams as enforcement.
- Report evidence by file and line, distinguish confirmed defects from hardening suggestions, and propose a minimal fix with regression tests.
- Do not issue a cancellation or interact with a live commerce provider.

## Create an inventory operations agent

**Request**

> Design an agent that can answer inventory questions and submit stock adjustments for approval. It must not change stock directly.

**Expected deliverable**

- Separate read-only inventory queries from stock-adjustment proposals.
- Define authenticated store scope, allowed read tools, validation rules, approval authority, and explicit stock-state transitions.
- Persist a proposal tied to exact SKU, quantity, location, requester, and policy evidence.
- Ensure approval is verified server-side and the inventory state is rechecked before execution.
- Add tests for out-of-scope SKU/location, invalid quantity, stale stock, repeated proposal, and unauthorized approval.

# Agensi Skill Listing

## Guardrailed E-commerce Operations Agent Builder

### Listing details

- **Skill name:** Guardrailed E-commerce Operations Agent Builder
- **Skill slug:** `guardrailed-ecommerce-operations-agent-builder`
- **Summary:** Build e-commerce operations agents with an integrated safety harness: deterministic business workflows, scoped tools, policy guardrails, human approval, and auditable actions.
- **Description:** Design, build, or review guardrailed e-commerce operations agents for orders, inventory, fulfillment, returns, refunds, and customer support. Integrate deterministic business policies with typed LLM tools, server-side authorization, safety guardrails, human-in-the-loop approvals, idempotency, and audit trails. Use when building commerce agents, agent safety harnesses, operational workflows, tool calling, SQL safety, or approval routing. A model proposal is never treated as permission or approval; the skill does not operate a live store.
- **Tech details:** Open Agent Skills `SKILL.md` format. Adapts to the user's repository and chosen stack. This project's reference stack is Python 3.11+, FastAPI, LangGraph/LangChain, PostgreSQL, SQLAlchemy, Streamlit, and pytest; these are examples, not package dependencies.
- **Tools used:** Project file reader/editor, Git, and the project's shell/build/test tools. A target implementation may integrate narrowly scoped read tools, commerce/payment/warehouse provider adapters, identity, approval storage, and audit storage. The skill itself requires no API keys and invokes no external service.
- **Tags:** `e-commerce`, `agentic-ai`, `operations`, `workflow`, `guardrails`, `human-in-the-loop`, `orders`, `inventory`, `refunds`, `LangGraph`
- **Logo:** [guardrailed-ecommerce-operations-agent-builder-512.png](skills/logos/guardrailed-ecommerce-operations-agent-builder-512.png) — combined square PNG, 512 x 512.

### The request (what the user types)

> Build an e-commerce support agent using my existing stack. It should answer scoped order and inventory questions, translate cancellation and refund requests into deterministic business workflows, require authorized human approval before consequential actions, and test that retries or prompt injection cannot bypass the controls.

### The result (what your agent delivers)

The agent inspects the existing code and policies, defines deterministic commerce state transitions and trust boundaries, implements scoped read tools and a proposal-to-approval-to-execution path, records auditable outcomes, adds focused tests for business rules and safety controls, and reports exact validation results and remaining production checks.

### Compatibility notes

This is a portable `SKILL.md` with standard YAML frontmatter and no agent-specific commands or runtime dependencies. It is intended for Claude Code, Codex CLI, Cursor, VS Code Copilot, Gemini CLI, and any other agent supporting the open Agent Skills format. Install locations and automatic activation depend on the host agent.

## Agensi submission checklist

- Upload `docs/skills/packages/guardrailed-ecommerce-operations-agent-builder.zip` as the skill package.
- Upload `docs/skills/logos/guardrailed-ecommerce-operations-agent-builder-512.png` as the listing logo.
- Use the listing name, summary, description, tags, and compatibility notes above.
- Test relevant and unrelated prompts in at least two compatible agents before publishing.
- Submit from the Agensi creator dashboard; publication requires the creator's account and review.

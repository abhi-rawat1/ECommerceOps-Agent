# Guardrailed E-commerce Operations Agent Builder

One reusable, agent-neutral skill for building e-commerce operations software and the safe agentic system around it: deterministic business rules, scoped tools, guardrails, approvals, audit, and verification.

## Contents

- `SKILL.md` — the standalone skill and its open Agent Skills metadata.
- `examples.md` — representative requests and expected agent deliverables.

## Install

Install this folder in the project- or user-level skills directory supported by your agent. Its folder name must match the `name` in `SKILL.md`: `guardrailed-ecommerce-operations-agent-builder`. The host must support the open Agent Skills format or allow Markdown skills to be loaded as instructions; installation paths and automatic activation vary by host.

`SKILL.md` is self-contained. This skill guides implementation and review; it does not operate a live commerce system.

## Repository layout

This root-level `skills/` folder is the one maintained, distributable source. The Agensi listing copy, combined logo, and generated upload ZIP are kept under `docs/` as publication assets; they are not a second source of the skill. The existing `.agents/skills/langgraph-support-workflow` is a separate, project-specific workflow helper and is not part of this package.

## Agensi package

The ZIP is generated from this folder and has `guardrailed-ecommerce-operations-agent-builder/` as its single top-level directory. Upload the ZIP and the combined square logo separately through the Agensi creator dashboard.

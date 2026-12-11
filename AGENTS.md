# AGENTS.md

## Mission
Build and maintain a deterministic-first, advisory-only nuclear safety multi-agent suite where human-in-the-loop controls and cryptographic auditability are mandatory invariants.

## Safety Engineering Guardrails
- **Advisory Only**: No agent or endpoint may autonomously trigger reactor trips, rod movements, valve actuations, or interlock overrides.
- **Deterministic Classification**: Threshold checks, rate-of-change alarms, barrier status, and safety interlock rules must remain deterministic and testable without external LLM API keys.
- **Tamper-Evident Logging**: Every telemetry assessment, proposed action evaluation, and operator acknowledgment must append a SHA-256 hash-chained entry to the audit trail.

## Workflow
1. Read relevant modules and tests before editing.
2. Keep functions small, strongly typed with Pydantic v2, and free of duplicated logic.
3. Add or update `pytest` tests for every behavioral change.
4. Run `python -m pytest` before committing.

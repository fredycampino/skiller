---
name: dev-skiller
description: Follow Skiller's architecture and coding conventions when developing the runtime or terminal UI.
---

# Skiller Development

Skiller is a Python monorepo for YAML-defined agent workflows.

- **Skiller**: the runtime in `packages/skiller`.
- **Stui**: the terminal UI in `apps/tui`.

Keep runtime and UI changes in separate tasks and commits. If a problem affects both, resolve the runtime issue first, then address the UI.

## Follow the Architecture Rules

Before proposing a runtime change, review the boundaries and dependency direction in the repository document `packages/skiller/docs/architecture/architecture.md`. Check the result against those rules before reporting completion.

## Follow the Code Style

Follow [use-python-style] and check your changes against its rules before reporting completion.

## YAML-Driven Behavior

- Keep YAML-driven behavior explicit, validated, and deterministic.
- Do not introduce hidden fallbacks that silently change the meaning of an omitted or invalid
  field.
- Resolve external YAML values into typed internal contracts before executing the operation.
- Given the same workflow snapshot, inputs, and persisted external events, control-flow decisions
  should be reproducible. Any nondeterministic external operation must be explicit in the workflow.

## Runtime Naming

- Follow `packages/skiller/docs/architecture/naming-style.md` for ports, infrastructure port implementations, datasources, and mappers.
- Do not use `context` as a generic suffix. Distinguish runtime context, agent context, LLM context,
  and other domain-specific contexts.
- Prefer precise names such as `run`, `turn`, `agent_id`, `context_id`,
  `agent_context_entries`, `tool_request`, or `current_step`.
- Translate a broad outer-layer name at the boundary when the inner component has a more precise
  domain term. For example, translate `step_id` to `agent_id` when entering an agent-specific
  component.

## Package Files

- Use namespace packages for new directories by default; do not add `__init__.py` automatically.
- Add `__init__.py` only for package initialization, an intentional public API through re-exports,
  or a proven tooling or runtime compatibility requirement.
- Do not add a docstring-only `__init__.py`.

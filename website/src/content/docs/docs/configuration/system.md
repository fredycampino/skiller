---
title: System
description: Define the agent's base instructions inline or from a file.
---

`system` defines the agent's base guidance in the flow YAML. [Instructions](/docs/configuration/instructions/) add reusable guidance to that message.

## Inline text

```yaml
- agent: reviewer
  system: |
    Review the submitted changes.
    Report actionable findings, ordered by severity.
  task: "Review the changes."
```

Inline text supports workflow templates. Use it for guidance specific to this agent.

## Load a file

```yaml
- agent: reviewer
  system:
    file: "./reviewer.md"
  instructions:
    - use-python-style
  task: "Review the changes."
```

Runtime reads `reviewer.md` as UTF-8 and appends the listed instructions to its text. The agent receives the content, not access to the source file.

| File reference | Resolution |
| --- | --- |
| `./reviewer.md` | Relative to the flow YAML directory. |
| `/opt/team/reviewer.md` | Absolute path. |
| `~/rules/reviewer.md` | User's home directory. |
| `${RULES_DIR}/reviewer.md` | Environment variable from the Runtime process. |

Export variables before starting Skiller. Variables must exist and be non-empty. File references and loaded content are not workflow-template rendered; expansion does not execute shell commands.

## File errors

A missing or unreadable file, or a missing or empty variable, produces `CONFIG_INVALID`. The model is not called. The flow continues to `next`, or completes if there is no next step, without failing the run.

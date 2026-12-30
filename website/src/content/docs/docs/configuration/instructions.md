---
title: Instructions
description: Add reusable Markdown guidance to an agent and configure instruction search paths.
---

Instructions are Markdown files appended to the agent's [system message](/docs/configuration/system/). Runtime loads their full text; it does not select instructions automatically from their descriptions.

## Add instructions to an agent

```yaml
- agent: developer
  system: "Help with this project."
  instructions:
    - use-python-style
    - dev-skiller/
    - "./local-rules.md"
  task: "Review the changes."
```

| Reference | Loads |
| --- | --- |
| `use-python-style` | `use-python-style.md` from the instruction paths. |
| `dev-skiller/` | All direct `*.md` files in that directory, alphabetically. |
| `./local-rules.md` | A file relative to the flow directory. |

There is no fallback between types: a simple name searches only for a file; a name ending in `/` searches only for a directory. Instructions are appended in their declared order, separated by blank lines.

## Instruction paths

Configure additional directories in `~/.skiller/settings/config.json`:

```json
{
  "instruction_paths": ["~/team/instructions", "/opt/shared/instructions"]
}
```

Search order:
1. Packaged `apps/instructions` directory from the installation.
2. Configured directories, in the listed order.

The first match wins. With `instruction_paths: []`, only the packaged directory is searched; the working directory is not added. Use `skiller config` to inspect the effective paths.

For example, `code-review` can load `~/team/instructions/code-review.md`; `code-review/` can load the Markdown files in `~/team/instructions/code-review/`.

## Instruction catalog

These instructions are bundled with Skiller. Add their names to the agent's `instructions` list.

| Name | Purpose |
| --- | --- |
| `use-iterative-tasks` | Solve tasks iteratively with the user: plan, approval, execution, and verification. |
| `use-response-style` | Keep responses concise and easy to scan. |
| `use-python-style` | Apply reusable Python coding conventions. |
| `use-memory` | Maintain persistent project memory in `.skiller/MEMORY.md`. |
| `use-skiller` | Start, inspect, and manage flows with the CLI. |
| `use-flows` | Create and configure workflow YAML. |
| `use-instructions` | Create, reference, and load agent instructions. |
| `use-permission` | Configure tool permissions. |
| `use-ddgs` | Use DDGS for search and document retrieval. |
| `use-lms` | Manage LM Studio models and inference services with its CLI. |
| `guide-first-agent` | Guide the creation of a first custom agent. |
| `dev-skiller/` | Load Skiller architecture, website, and contribution guidance together. |

See [Custom instructions](/docs/configuration/custom-instructions/) to create and add your own.

## Explicit files and variables

Explicit file references bypass the search paths. They accept absolute paths, `~/`, and Runtime environment variables such as `${RULES_DIR}/review.md`. Relative results resolve from the flow directory.

Export variables before starting Skiller. They must exist and be non-empty. References and file contents are not workflow-template rendered.

## Loading errors

Missing or unreadable files, missing directories, directories without `*.md` files, and missing or empty variables produce `CONFIG_INVALID`. The model is not called. The flow continues to `next`, or completes if there is no next step, without failing the run.

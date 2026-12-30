---
name: use-flows
description: Design, review, and test Skiller YAML flows. Use when creating a flow or changing its steps, inputs, routing, or agent configuration.
---

# Use Skiller Flows

## What a Flow Is

A flow is a declarative `.yaml` program. It defines named steps and their execution path; Skiller Runtime executes it.

## Start with the Flow Schema

Use `packages/skiller/docs/flows/flow-schema.md` as the source of truth for root fields, steps, inputs, templates, and end actions.

## Flow Location and Naming

Keep related flows together, for example `flows/<group>/<name>.yaml`. Use stable, descriptive flow and step names.

## Define the Execution Path

Set `start` to an existing first step. Use `next` for normal progression and ensure every target exists. Use `when` or `switch` for conditional paths and provide a safe fallback for user-controlled input.

## Choose Step Types

Read `packages/skiller/docs/steps/<step-type>.md` before using a step. Prefer the smallest existing step type: `assign` for values, `when` and `switch` for routing, waits for external input, `shell` for bounded local commands, `agent` for LLM work, `mcp` for external tools, and `notify` or `send` for output.

## Pass Inputs and Step Outputs

Declare values needed when the flow starts as `inputs`. Read prior outputs with `{{output_value("step_id").field}}`; do not read `step_executions.<step_id>.output.value` directly.

## Use Template Context

Use `packages/skiller/docs/flows/flow-context.md` for template namespaces and output shapes. Common values are `{{flow.dir}}`, `{{flow.run_id}}`, and `{{runtime.python}}`.

## Select Agent Configuration Explicitly

For each new or updated `agent` step, prefer an explicit profile:

```yaml
- agent: reviewer
  config:
    file: "./profiles/reviewer.json"
  system: "Review the requested changes."
  task: "{{inputs.task}}"
```

`config` must contain exactly `file`, a non-empty string. References accept
absolute paths, `~`, relative paths, `$PROFILE_FILE`, and concatenations such as
`${PROFILE_DIR}/reviewer.json`. Variables come from the Runtime environment;
missing or empty variables are errors. Expansion happens once, without shell
execution. Relative results start at the directory containing the flow YAML.
Do not use templates such as `{{flow.dir}}`, `{{env.PROFILE_FILE}}`, or
`{{inputs.profile}}` in `config.file`. An explicit missing or invalid profile
fails without falling back to another file.

The selected profile overrides global configuration by root section, without
recursive merging, and replaces the conventional local profile. Implicit
`agent.json` discovery beside the YAML still works but is planned for
deprecation; do not rely on it for new flows. This does not deprecate the global
`~/.skiller/settings/agent.json`. Read `packages/skiller/docs/agent/agent-config.md` and
[use-permission] before configuring tools or changing model settings.

## Load a System Prompt from a File

`system` can remain inline or load a UTF-8 file with the same reference syntax as
`config.file`:

```yaml
system:
  file: "${PROMPT_DIR}/reviewer.md"
```

Absolute paths, `~`, and external files are supported; relative paths start at
the flow YAML directory. Missing/empty variables and file read errors fail
without fallback. Do not use `{{...}}` templates in `system.file`; file contents
are loaded as text without template expansion. `instructions` uses the same path rules for non-slug references, including
external files.

## Add Reusable Instructions

Declare instructions as an ordered list. Runtime appends their UTF-8 text to `system` in that order. See [use-instructions] for authoring conventions.

```yaml
instructions:
  - use-response-style
  - "./rules.md"
  - "../shared/security.md"
  - "${INSTRUCTIONS_DIR}/${PROFILE_NAME}.md"
```

For names matching `[a-z][a-z0-9_-]*`, Runtime searches packaged instructions first, then configured `instruction_paths` in order. Within each root, it loads all `<name>/*.md` files alphabetically or, if the directory does not exist, `<name>.md`. The first match wins. A matching directory without Markdown files is an error.

Other entries are file references resolved like `system.file`. Use `./` to force a relative file reference. Classification precedes variable expansion. Neither references nor file contents support template rendering. Omit `instructions` or use `[]`, not `null`, when no instructions are needed.

## Use Flow-Local Helpers

In template-enabled fields, reference files beside the YAML with `{{flow.dir}}`.
Run Python helpers with `{{runtime.python}}`, not `python` or `python3` from
`PATH`. For the agent shell tool, the helper paths and effective `cwd` must be
explicitly permitted, and the executable must be authorized when the command
allowlist is enabled. The automatic Runtime Python path permission does not
permit its command or the entire venv. A flow `shell` step and the agent's
`shell` tool are different contracts; read their respective documentation.

Relative tool permission paths start at the flow directory, not the selected
profile directory. Neither `{{flow.dir}}` nor `{{runtime.cwd}}` grants automatic
access. Tool-call paths have execution semantics: `files.path` starts at the
Runtime working directory; command paths start at shell's effective `cwd`.
Moving a profile must not change the base of its configured permission paths.

## Define User-Facing Messages and Actions

Keep prompts and messages concise and actionable. Use the schema and `packages/skiller/docs/steps/notify.md` for flow end actions and notify actions.

## Handle Branches and Failures

Make each branch explicit. Ensure expected failure paths give the user a useful outcome and only add root end actions when the run needs one.

## Keep Flows Safe

Do not store secrets in YAML, prompts, examples, or output. Keep business logic out of large shell commands. Do not put TUI-only behavior in Runtime flows or run destructive/external actions without explicit approval.

## Validate Flow Structure

Use `packages/skiller/docs/flows/flow-checker.md` to validate YAML structure, required fields, the step graph, and output references.

## Verify Runtime Readiness

Use `packages/skiller/docs/flows/flow-readiness-checker.md` when a flow depends on local services such as webhooks or channels.

## Test a Flow Safely

Use an isolated `SKILLER_DB_PATH` for end-to-end checks. Do not test flows that change user configuration, credentials, external services, or user data without explicit approval.

Check `skiller config` for effective `flow_paths`. For `@group/name`, Runtime checks `group/name.yaml` before `group/name/name.yaml` in each root. Alternatively, pass the YAML path directly. See [use-skiller] for CLI examples:

```bash
skiller run @group/name
skiller run ./flows/group/name.yaml
```

Use repeatable `--arg key=value` options for declared inputs. Add `--detach` only when the caller should return immediately after worker dispatch.

## Common Mistakes

Avoid missing `start` or `next` targets, invalid output paths, undeclared inputs, unsafe branch fallbacks, secrets in flow content, and oversized shell steps.

## Skiller Demos

- [Create a custom agent](https://skiller.run/docs/demos/custom-agent/)
- [Trigger an agent with a webhook](https://skiller.run/docs/demos/agent-webhook/)
- [Automate a pull request](https://skiller.run/docs/demos/automate-a-pull-request/)

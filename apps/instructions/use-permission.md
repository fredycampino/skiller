---
name: use-permission
description: Configure Skiller agent profiles and tool permissions. Use when selecting a profile or troubleshooting shell and file access.
---

# Agent Configuration and Tool Permissions

Never bypass permission checks. Grant only the access required for the task.
For implementation details, see `packages/skiller/docs/agent/agent-config.md`
and `packages/skiller/docs/agent/agent-config-tools.md` in the repository.

## Select the profile explicitly

For new or updated flows, declare `config.file` on the `agent` step:

```yaml
- agent: reviewer
  config:
    file: "~/.skiller/profiles/agent.reviewer.json"
  system: "Review the requested changes."
  task: "{{inputs.task}}"
```

The profile can have any filename. `config.file` accepts absolute paths, `~`,
relative paths, `$PROFILE_FILE`, and concatenations such as
`${PROFILE_DIR}/reviewer.json`. Relative paths start at the directory containing
the flow YAML. Variables come from the Runtime process environment, must exist
and be non-empty, and are expanded once. Do not use `{{...}}` templates in this
field. An explicit missing or invalid profile is an error, not a fallback.

The selected profile overrides the global `~/.skiller/settings/agent.json` by
root section, without recursive merging. An explicit profile replaces the
conventional local profile; the two are not combined. When `config.file` is
omitted, the Runtime still uses `agent.json` beside the YAML if present, otherwise
only the global file. This implicit local discovery is planned for deprecation;
prefer explicit `config.file`. The global configuration remains supported.

Do not use `AGENT_AGENT_CONFIG_FILE`; that process-wide override was removed.
An `export` in a shell child does not change the Runtime environment used to
resolve `config.file`.

## Configuration paths and templates

Relative paths inside `tools` always start at the directory containing the flow
YAML, even when the profile is external or the tools come from global settings.
`./` and `{{flow.dir}}` denote that same directory, not the profile directory.
Absolute paths and `~` are also supported.

Supported path templates:

- Shell: `{{flow.dir}}`, `{{runtime.cwd}}`, `{{runtime.python}}`, `{{runtime.venv}}`.
- Files: `{{flow.dir}}`, `{{runtime.cwd}}`, `{{runtime.venv}}`.

Other templates are invalid in tool permission paths. The `$VAR` expansion of
`config.file` does not apply to these permission fields. A template only names a
location; it does not grant access automatically.

## Shell permissions

- `tools.shell.allowed_paths`: permitted locations for `cwd` and command paths.
- Neither the flow directory nor the Runtime working directory is automatically
  permitted. Declare them explicitly when needed.
- Only the Runtime Python executable path is permitted automatically. This does
  not permit the entire venv or add Python to `allowed_commands`.
- `tools.shell.allowed_commands`: executable names permitted when
  `allowlist_enabled` is `true`. An empty command allowlist blocks execution.
- Path permission and command authorization are separate checks. Both must pass
  when the command allowlist is enabled.

For tool calls, omitted `cwd` uses the Runtime working directory; relative `cwd`
starts there too. The result must be permitted. Relative paths in the command
start at its effective `cwd`. The order of `allowed_paths` never selects `cwd`.
Use an explicit permitted absolute `cwd` when the Runtime working directory is
not allowed. Do not assume that tool-call arguments expand configuration templates.

## One-time shell approval (`oneshot`)

If `shell` denies a command or path and `oneshot` is available, you can call
`oneshot` with the same command and working directory.

The tool asks the user for permission to run the command once. It waits for
the user's decision and runs the command only if approved.

If the user denies the request and you cannot continue without the command,
stop and ask the user how to proceed.

**Be careful:** The command will run in the user's environment without the
command or path restrictions imposed by `shell`.

## File permissions

- `tools.files.read`: read access.
- `tools.files.write`: write and edit access.
- `tools.files.all`: read, write, and edit access.
- No paths are permitted automatically, including the flow directory and Runtime
  working directory.

Relative `files.path` arguments in tool calls start at the Runtime working
directory, not the flow or profile directory. Prefer concrete absolute paths
when these locations differ.

## Missing permissions

For a one-time command, use `oneshot` if available. If the task repeatedly
requires the same command or path, ask the user whether to add it to
`tools.shell.allowed_commands` or `tools.shell.allowed_paths` as appropriate.

Before editing permissions, identify the effective profile, the exact change,
and whether it affects only that profile or all agents using global settings.
Wait for explicit approval. Approval for a single execution does not authorize
a configuration change. Never disable the allowlist to bypass a denial.

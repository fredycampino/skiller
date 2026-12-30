---
title: Debug settings
description: Debug settings enable diagnostic logs for LLM requests and responses.
---

Debug settings enable diagnostic logs for LLM requests and responses.

## Configure debug

Skiller uses the debug section from the [agent profile](/docs/configuration/agent-profiles/) first. Select the profile in the workflow YAML:

```yaml
- agent: reviewer
  config:
    file: "~/.skiller/profiles/agent.reviewer.json"
```

If the profile has no such section, Skiller uses the settings in `~/.skiller/settings/agent.json`, the [global agent configuration](/docs/configuration/global-agent/). If neither defines it, Skiller uses the defaults below.

The profile replaces the entire section. Omitted fields use their defaults rather than inheriting individual global values.

## Debug section shape

Both files use the same structure:

```json
{
  "debug": {
    "log_request": true,
    "log_streaming": false,
    "log_request_file": null,
    "log_override_file": true
  }
}
```

## Fields

| Field | Description | Default |
| --- | --- | --- |
| `log_request` | Enables request and response logging. | `false` |
| `log_streaming` | Captures streaming events where supported, when request logging is enabled. | `false` |
| `log_request_file` | Log destination; null, empty, or omitted uses the provider-specific path below. | `null` |
| `log_override_file` | Reuses the destination for each request instead of creating timestamped files. | `true` |

## Log files

Without a custom destination, logs use `~/.skiller/logs/request/<provider>/request.json`. With `log_override_file` enabled, each new request replaces the previous log. Disable it to keep separate timestamped files.

### Custom destination paths

| Example | Resolution |
| --- | --- |
| `/logs/request.json` | Absolute path. |
| `~/logs/request.json` | Current user's home directory. |
| `./logs/request.json` | Relative to the flow YAML directory, not the profile or global configuration file. |
| `$LOG_DIR/request.json` or `${LOG_DIR}/request.json` | Variables from the Runtime process environment. |
| `{{flow.dir}}/logs/request.json` | Directory containing the flow YAML. |
| `{{runtime.cwd}}/logs/request.json` | Runtime working directory. |

### Example: write to a file

In the agent profile JSON:

```json
{
  "debug": {
    "log_request": true,
    "log_request_file": "./logs/llm.json",
    "log_override_file": true
  }
}
```

This writes to `logs/llm.json` beside the flow YAML. Each request replaces the file. Set `log_override_file` to `false` to keep timestamped files instead.

For an environment variable, use `"log_request_file": "$SKILLER_LOGS/llm.json"` and export `SKILLER_LOGS` before starting Skiller.

### Errors and retries

- Missing or empty variable, unknown template, or invalid path: `CONFIG_INVALID` identifies `debug.log_request_file`. No model call; the flow continues without failing the run.
- File read/write failure: silently ignored; the next request retries.
- `log_request: false`: no path resolution or logging.

Only `{{flow.dir}}` and `{{runtime.cwd}}` are supported templates. Relative paths resolve from the flow directory. No shell commands are executed.

### Streaming and privacy

Streaming capture is implemented by Codex and Bedrock. The OpenAI-compatible adapter does not use log_streaming.

Logs can contain conversation content and tool data. Keep them private and disable request logging when diagnostics are no longer needed. These settings are separate from the Runtime logging level.

## Defaults

These values apply in memory when neither configuration defines the section; Skiller does not create a file with this JSON:

```json
{
  "debug": {
    "log_request": false,
    "log_streaming": false,
    "log_request_file": null,
    "log_override_file": true
  }
}
```

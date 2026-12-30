---
title: Runtime configuration
description: Configure the runtime database, logging, webhook server, and workflow and instruction search paths.
---

Runtime configuration controls the database, logging, webhook server, and workflow and instruction search paths. By default, Skiller creates a minimal configuration at `~/.skiller/settings/config.json`.

Use `SKILLER_RUNTIME_CONFIG_FILE` to select another existing file:

```bash
SKILLER_RUNTIME_CONFIG_FILE=~/skiller-config.json skiller run @flows
```

## Configuration file

The configuration has the following structure:

```json
{
  "runtime": {
    "db_path": "~/.skiller/runtime/global.db",
    "log_level": "INFO"
  },
  "webhooks": {
    "host": "127.0.0.1",
    "port": 8001
  },
  "flow_paths": [
    "$SKILLER_FLOWS",
    "~/team/flows",
    "{{runtime.cwd}}/flows"
  ],
  "instruction_paths": [
    "$SKILLER_INSTRUCTIONS",
    "~/team/instructions",
    "{{runtime.cwd}}/instructions"
  ]
}
```

New default configuration files contain:

```json
{
  "runtime": {
    "db_path": "~/.skiller/runtime/global.db"
  },
  "flow_paths": ["$SKILLER_FLOWS"],
  "instruction_paths": ["$SKILLER_INSTRUCTIONS"]
}
```

Existing configuration files are not updated automatically. If either list is omitted, its additional search paths are empty.

## runtime

Controls the database used to persist runs and events, and the runtime logging level.

| Field | Description | Default |
| --- | --- | --- |
| `db_path` | SQLite database for runs, events, and persisted state. | `~/.skiller/runtime/global.db` |
| `log_level` | Runtime logging level. | `INFO` |

The default database is shared across working directories. Existing databases elsewhere are not moved or merged automatically.

Use `SKILLER_DB_PATH` to override the database path without changing the configuration file:

```bash
SKILLER_DB_PATH=/tmp/skiller-test.db skiller run @flows
```

## webhooks

Sets the listening address and port of the local webhook server.

| Field | Description | Default |
| --- | --- | --- |
| `host` | Listening address. | `127.0.0.1` |
| `port` | Listening port. | `8001` |

Manage the server with:

```bash
skiller server start
skiller server status
skiller server stop
```

Restart the server after changing its host or port.

For external requests, use HTTPS and webhook authentication; see [Trigger an agent with a webhook](/docs/demos/agent-webhook/).

## flow_paths

Lists additional directories searched for workflow references such as `@helper`.

| Field | Description | Default |
| --- | --- | --- |
| `flow_paths` | Additional workflow search directories. | New config: `["$SKILLER_FLOWS"]`; omitted: `[]`. |

Keep agents in different directories:

```text
~/personal-agents/
└── helper/
    └── helper.yaml

~/work-agents/
└── reviewer/
    └── reviewer.yaml
```

Add search directories to `flow_paths` in your configuration file:

```json
{
  "flow_paths": [
    "$SKILLER_FLOWS",
    "{{runtime.cwd}}/flows",
    "~/personal-agents",
    "~/work-agents"
  ]
}
```

`$SKILLER_FLOWS` uses the environment variable exported before starting Skiller; if missing or empty, that entry is ignored. The template `{{runtime.cwd}}` is replaced with the Runtime working directory: when started from `/home/me/project`, `{{runtime.cwd}}/flows` resolves to `/home/me/project/flows`, not a directory beside `config.json`.

Start either agent by name with `@`, without typing its full path:

```bash
skiller run @helper
skiller run @reviewer
```

Search order: packaged flows, the Runtime working directory, then configured `flow_paths` in order.

## instruction_paths

Lists additional directories searched for instruction names such as `code-review` or `team-rules/`.

```json
{
  "instruction_paths": ["$SKILLER_INSTRUCTIONS", "~/team/instructions"]
}
```

Packaged instructions are searched first, followed by configured paths in order. The working directory is not added. See [Instructions](/docs/configuration/instructions/) for file and directory references.

## Variables in search paths

Both lists accept `$VAR` and `${VAR}` from the Runtime process environment:

```bash
export SKILLER_FLOWS="$HOME/agents"
export SKILLER_INSTRUCTIONS="$HOME/.skiller/instructions"
skiller run @helper
```

- Export variables before starting Skiller.
- If a referenced variable is missing, empty, or whitespace-only, that entire path entry is ignored without error. Other entries and built-in paths remain available.
- Each entry represents one directory, not a colon-separated list.
- `~` expands to the home directory; `{{runtime.cwd}}` expands to the Runtime working directory. Other templates are not supported.
- Relative paths resolve from the configuration file's directory.

Use `skiller config` to inspect the effective search paths.

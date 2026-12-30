---
name: use-skiller
description: Use the Skiller CLI to start, inspect, resume, and manage flows and agent runs.
---

# Skiller CLI Quick Guide

Replace placeholders such as `<run_id>` with actual values. For command details, see `packages/skiller/docs/cli/catalogue.md` in the repository.

## Start a Run

Open STUI and start a packaged, local, or configured flow:

```bash
skiller @flows
skiller @pr --arg owner=my-org --arg repo=my-repo --arg head=feature/demo --arg base=main \
  --arg title="Add a sample flow" --arg body="Add a flow that demonstrates user input."
```

On first use, when the runtime database does not exist, STUI ignores the initial reference and runs the existing `auth → info → flows` onboarding sequence.

By default, `skiller run` waits until the run pauses or finishes. Use a flow name or a YAML file:

```bash
skiller run @flows
skiller run @reportes/diario
skiller run ./my-flow.yaml
```

Use `--detach` to return as soon as the worker starts:

```bash
skiller run ./my-flow.yaml --detach
```

Pass root inputs with repeated arguments:

```bash
skiller run @pr --arg owner=my-org --arg repo=my-repo --arg head=feature/demo --arg base=main \
  --arg title="Add a sample flow" --arg body="Add a flow that demonstrates user input."
```

## Inspect a Run

Read the current run state:

```bash
skiller status <run_id>
```

List recent runs:

```bash
skiller runs
skiller runs --status WAITING
skiller runs --status FAILED --limit 50
```

Read raw runtime events:

```bash
skiller logs <run_id>
```

Use `status` for the current snapshot and `logs` when you need event payloads,
ordering, or failure details.

Show the effective runtime configuration:

```bash
skiller config
```

## Continue a Waiting Run

For a run blocked on human input:

```bash
skiller input receive <run_id> --text "database timeout"
```

To wait for the next pause or completion, use the `sequence_after` value returned by `input receive`. Do not send the input again.

```bash
skiller input wait <run_id> --after <sequence_after>
```

For a run blocked on a webhook:

```bash
skiller webhook receive github-ci build-42 --json '{"status": "ok"}'
```

For generic channel ingress:

```bash
skiller channel receive alerts build-42 --json '{"text": "done"}'
```

`channel` is experimental. Use `input` and `webhook` for stable public flows.

## Resume Explicitly

Most ingress commands dispatch worker resume when they match a waiting run. Use
`resume` directly when you need to retry or continue a run manually:

```bash
skiller resume <run_id>
```

## Agent Operations

Interrupt the active agent turn without deleting the run:

```bash
skiller agent interrupt <run_id>
```

Inspect context-window statistics:

```bash
skiller agent stats <run_id> --agent <agent_id>
```

## Server Operations

Manage the local webhook server process:

```bash
skiller server start
skiller server status
skiller server stop
```

## Cleanup

Delete a run and database rows tied to it:

```bash
skiller delete <run_id>
```

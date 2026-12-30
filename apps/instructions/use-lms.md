---
name: use-lms
description: Use the LM Studio CLI to serve models without the graphical app. Follow this guide when managing the daemon, HTTP server, or loaded model instances.
---

# Headless LM Studio Usage

Run commands on the model host. Replace placeholders before running examples. Check the installed version's `--help` or the [official documentation](https://lmstudio.ai/docs/developer) for available options.

## Components and Prerequisites

- **`llmster`**: the LM Studio background service that allows operation without opening the graphical application.
- **`lms`**: the LM Studio command-line tool. It manages the service, models, and HTTP server. It is not the Skiller command-line tool.

Verify that these components are installed. If they are missing, request their installation.

Also request permission to run the `lms` command and access its installation path. If `lms` is not on the PATH, use its installed location.

## 1. Start the Background Service

On the server machine, check the status of `llmster` and start it if stopped:

```bash
lms daemon status
lms daemon up
```

## 2. Start the HTTP Server

Use localhost for local clients. Only replace `127.0.0.1` with the host’s LAN address when the user requests network access.

```bash
lms server start --bind 127.0.0.1 --port 1234
```

## 3. Choose a Model

List the models available on disk and the instances currently loaded in memory:

```bash
lms ls
lms ps
```

## 4. Load, Unload, and Switch Models

Choose a model key from `lms ls`. If no suitable instance is already loaded, this example uses maximum GPU offload, a 32K context, one slot, and MTP disabled:

```bash
lms load <MODEL_KEY> --gpu max --context-length 32768 --parallel 1 --no-speculative-draft-mtp
lms ps
```

**Load only once** and reuse the instance. Repeating `lms load` may create a duplicate instance and consume more VRAM. The 32K context is a limit, not the number of tokens used by each request.

To unload an instance, use its identifier from `lms ps`:

```bash
lms unload <INSTANCE_ID>
```

To switch models, wait for requests to finish, unload the current model, and load the new one:

```bash
lms unload <CURRENT_IDENTIFIER>
lms load <NEW_MODEL>
lms ps
```

Also update the model identifier in the client. Refer to `lms load --help` to adjust the load settings for the new model.

Use this only when all instances can be stopped without disrupting other clients:

```bash
lms unload --all
```

## 5. Stop the HTTP Server

```bash
lms server stop
lms server status
```

This stops the API; do not use it as a substitute for unloading models. To also free memory and shut down the background service:

```bash
lms unload --all
lms daemon down
```

## Idle Power Consumption

A loaded model occupies VRAM and may increase GPU power consumption even when no inference is running. The increase depends on the hardware, model, and runtime configuration.

Unload only the unused instance with `lms unload <INSTANCE_ID>`. The HTTP server can remain running. To unload a model automatically after a period of inactivity, add `--ttl <seconds>` when loading it.

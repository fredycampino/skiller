---
title: Codex adapter
description: Configure providers that use the Codex Responses integration.
---

Uses the Codex Responses integration with OAuth credentials. This adapter connects to the Codex service, not arbitrary OpenAI Responses endpoints.

Built-in provider using this adapter:

- OpenAI Codex (`codex`)

## Override providers

Customize the built-in `codex` provider by overriding its definition in your [user provider catalog](/docs/configuration/llm-providers/):

```json
{
  "providers": {
    "codex": {
      "enabled": true,
      "credentials_file": "~/.skiller/secrets/openai-codex.json",
      "timeout_seconds": 600,
      "parallel_tool_calls": true,
      "models": [
        {
          "model": "gpt-6.3-astra",
          "context_window_tokens": 1050000
        }
      ]
    }
  }
}
```

Include only the fields you want to change. Omitted fields, including `adapter`, are inherited from the built-in catalog definition. If supplied, `models` replaces the entire inherited list. Use model identifiers available to your account.

## Define new Codex-based providers

Use a new provider name and declare `"adapter": "codex"`, following the definition above:

```json
{
  "providers": {
    "my-codex": {
      "adapter": "codex",
      "...": "..."
    }
  }
}
```

`"..."` represents the remaining provider fields from the previous example; it is not a configuration field. This adds a separate connection without changing the built-in provider. Select its name in your [agent configuration](/docs/configuration/model-selection/).

## Provider fields

The defaults below are the values in the built-in codex definition. A new provider must declare these fields explicitly.

| Field | Description | Default |
| --- | --- | --- |
| `enabled` | Makes the provider available. | `true` |
| `credentials_file` | Path to the OAuth credentials file. | `~/.skiller/secrets/openai-codex.json` |
| `timeout_seconds` | Positive request timeout in seconds. | `600` |
| `parallel_tool_calls` | Requests parallel tool calls in the general Responses transport; the lite transport disables them. | `true` |
| `models` | Available models; replaces the complete inherited list. | From the included catalog |

## Credentials

Use [Add an LLM provider](/docs/getting-started/add-an-llm-provider/) to authenticate with Codex. Authentication creates the OAuth credentials file; reference it rather than copying its contents into provider configuration.

The credentials file must exist and be valid. Access to a configured model depends on your account.

## Models

| Field | Description | Default |
| --- | --- | --- |
| `model` | Codex model identifier. | Required for each model entry |
| `context_window_tokens` | Positive context window size in tokens. | Required for each model entry |

Defining models replaces the full inherited list. For agent-level provider and model selection, see [Model selection](/docs/configuration/model-selection/). For reasoning levels and defaults, see [Model effort](/docs/configuration/model-effort/).


## Model context limits

The built-in catalog records the model's published total context window, not the
Codex client's default window or configuration-override cap. Each included model
has a 1,050,000-token context window, a 922,000-token maximum input and a
128,000-token maximum output according to its OpenAI model reference.

| Model | Total context | Official reference |
| --- | --- | --- |
| 6.3 Astra | 1,050,000 | [gpt-6.3-astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra) |
| 6.2 Sol | 1,050,000 | [gpt-6.2-sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol) |
| 6.2 Astra | 1,050,000 | [gpt-6.2-astra](https://developers.openai.com/api/docs/models/gpt-6.2-astra) |
| 6.1 Terra | 1,050,000 | [gpt-6.1-terra](https://developers.openai.com/api/docs/models/gpt-6.1-terra) |
| 6.1 Sol | 1,050,000 | [gpt-6.1-sol](https://developers.openai.com/api/docs/models/gpt-6.1-sol) |
| 6 Astra | 1,050,000 | [gpt-6-astra](https://developers.openai.com/api/docs/models/gpt-6-astra) |
| 6 Luna | 1,050,000 | [gpt-6-luna](https://developers.openai.com/api/docs/models/gpt-6-luna) |
| 5.6 Sol | 1,050,000 | [gpt-5.6-sol](https://developers.openai.com/api/docs/models/gpt-5.6-sol) |
| 5.6 Terra | 1,050,000 | [gpt-5.6-terra](https://developers.openai.com/api/docs/models/gpt-5.6-terra) |
| 5.6 Luna | 1,050,000 | [gpt-5.6-luna](https://developers.openai.com/api/docs/models/gpt-5.6-luna) |

The Codex client metadata separately declares an 872,000-token maximum for client
configuration overrides. That field does not establish a Responses Lite API
limit; no separate Lite service limit has been verified here.

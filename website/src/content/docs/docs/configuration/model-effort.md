---
title: Model effort
description: Configure reasoning effort and understand each adapter's model-specific mapping.
---

Model effort controls the reasoning level requested from the model. Its meaning depends on the adapter, provider, and model; higher effort is not an output token limit or a guarantee of better results.

## Configure model effort

Skiller uses the LLM section from the agent profile first (see [Agent profiles](/docs/configuration/agent-profiles/)). This is the file selected in the workflow YAML:

```yaml
- agent: reviewer
  config:
    file: "~/.skiller/profiles/agent.reviewer.json"
```

If the profile has no LLM section, Skiller uses the settings in `~/.skiller/settings/agent.json`, the [global agent configuration](/docs/configuration/global-agent/).

If neither file defines it, configuration validation fails: an agent requires a provider and model.

## LLM section shape

Set `effort` alongside your existing provider and model selection. The `"..."` values below are placeholders; see [Model selection](/docs/configuration/model-selection/) for those fields.

Both files use the same structure:

```json
{
  "llm": {
    "provider": "...",
    "model": "...",
    "effort": 3
  }
}
```

Adding the LLM section to a profile replaces the entire global section. Both provider and model must be present; omitted effort is left unset rather than inherited.

## Fields

| Field | Description | Default |
| --- | --- | --- |
| `effort` | Optional integer from 0 to 5. The adapter and model determine the API setting. | Unset; adapter/model policy applies |

Omitted effort and explicit `null` have the same behavior. Configuration rejects values outside 0–5, booleans, and non-integer values.

## Adapter mappings

Skiller's mappers translate effort into the corresponding API setting and apply model-specific adjustments where implemented to find the closest supported match. This is not automatic negotiation: not every model supports every level.

### OpenAI-compatible adapter

Sends `reasoning_effort` at the request root. The mapping is shared across providers and models using this adapter.

| Agent effort | API `reasoning_effort` |
| --- | --- |
| Omitted / `null` | Not sent; provider/model default applies |
| 0 | `low` |
| 1 | `low` |
| 2 | `medium` |
| 3 | `high` |
| 4 | `xhigh` |
| 5 | `max` |

Support depends on the provider and model. Skiller does not retry with a lower level if the provider rejects the mapped value.

### Bedrock adapter — Anthropic

Explicit effort enables adaptive thinking and sets `output_config.effort` in the additional model request fields.

| Agent effort | Opus 4.6 / Sonnet 4.6 | Other Anthropic models |
| --- | --- | --- |
| Omitted / `null` | Thinking disabled; effort not sent | See the unset-effort policy below |
| 0 | `low` | `low` |
| 1 | `low` | `low` |
| 2 | `medium` | `medium` |
| 3 | `high` | `high` |
| 4 | `high` | `xhigh` |
| 5 | `max` | `max` |

The level-4 adjustment applies to model IDs `claude-opus-4-6-v1` and `claude-sonnet-4-6`, including inference profile prefixes. Other Anthropic models receive the base mapping without further capability negotiation; use levels supported by your model.

When effort is omitted or `null`, the current mapper applies this policy rather than inheriting the provider's effort default:

| Model | Thinking | API effort |
| --- | --- | --- |
| Opus 5.5, Fable 5, Fable 5.1 | `adaptive` | `medium` |
| Other Anthropic models | `disabled` | Not sent |

Other Bedrock models ignore effort. In the configuration example above, level 3 requests adaptive thinking with `high` effort for Opus 4.6.

### Ollama adapter

Each model can define an `effort_mapping` containing exactly five boolean or non-empty string values supported by that model. The selected value is sent as native `think`.

| Agent effort | With model `effort_mapping` | Without mapping |
| --- | --- | --- |
| Omitted / `null` | `think` not sent | `think` not sent |
| 0 | First value | `think` not sent |
| 1 | First value | `think` not sent |
| 2 | Second value | `think` not sent |
| 3 | Third value | `think` not sent |
| 4 | Fourth value | `think` not sent |
| 5 | Fifth value | `think` not sent |

Explicit `false` mapping values are preserved. Zero selects the same value as one; it does not automatically disable thinking. When `think` is omitted, Ollama and the model determine the behavior. See [Ollama effort mapping](/docs/configuration/ollama-adapter/#effort-mapping) for configuration examples.

### Codex adapter

Both General and Lite map agent effort to API `reasoning.effort` by model. Omitted or `null` effort selects the model default.

| Model | Omitted / `null` | 0 | 1 | 2 | 3 | 4 | 5 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 6.3 Astra | `low` | `low` | `medium` | `high` | `xhigh` | `max` | `max` |
| 6.2 Sol | `low` | `low` | `medium` | `high` | `xhigh` | `max` | `max` |
| 6.2 Astra | `low` | `low` | `medium` | `high` | `xhigh` | `max` | `max` |
| 6.1 Terra | `low` | `low` | `medium` | `high` | `xhigh` | `max` | `max` |
| 6.1 Sol | `low` | `low` | `medium` | `high` | `xhigh` | `max` | `max` |
| 6 Astra | `low` | `low` | `medium` | `high` | `xhigh` | `max` | `max` |
| 6 Luna | `medium` | `low` | `medium` | `high` | `xhigh` | `max` | `max` |
| 5.6 Sol | `low` | `low` | `medium` | `high` | `xhigh` | `max` | `max` |
| 5.6 Terra | `medium` | `low` | `medium` | `high` | `xhigh` | `max` | `max` |
| 5.6 Luna | `medium` | `low` | `medium` | `high` | `xhigh` | `max` | `max` |

Effort 0 requests `low`, not disabled reasoning. Efforts 4 and 5 request `max`. Persistent reasoning is not supported. The numeric mapping is Skiller policy; model API capabilities must not be inferred from Codex client labels. Models without a mapping reject explicit effort; when unset, they retain the existing `medium` default.

## Defaults

When effort is omitted or `null`, Skiller applies the adapter policy without creating or updating a configuration file:

| Adapter |
| --- |
| OpenAI-compatible |
| Bedrock Anthropic |
| Ollama |
| Codex |

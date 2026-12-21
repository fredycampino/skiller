---
title: Model selection
description: Choose the provider and model for your agents.
---

Model selection defines which LLM an agent uses. Choose a provider and model from your [provider catalog](/docs/configuration/llm-providers/); connection settings and credentials belong in that catalog.

## Configure agent model

Skiller uses the LLM section from the agent profile first (see [Agent profiles](/docs/configuration/agent-profiles/)). This is the file selected in the workflow YAML:

```yaml
- agent: reviewer
  config:
    file: "~/.skiller/profiles/agent.reviewer.json"
```

If the profile has no LLM section, Skiller uses the settings in `~/.skiller/settings/agent.json`, the [global agent configuration](/docs/configuration/global-agent/).

If neither file defines it, configuration validation fails: an agent requires a provider and model.

## LLM section shape

Both files use the same structure:

```json
{
  "llm": {
    "provider": "bedrock",
    "model": "us.anthropic.claude-opus-4-6-v1",
    "effort": 3
  }
}
```

Adding the LLM section to a profile replaces the entire global section. Both provider and model must be present; omitted effort is left unset rather than inherited.

## Fields

| Field | Description | Default |
| --- | --- | --- |
| `provider` | Provider name in the catalog. | Required; no default |
| `model` | Model identifier declared by that provider. | Required; no default |
| `effort` | Optional reasoning level; see [Model effort](/docs/configuration/model-effort/). | Not set |

## Defaults

Skiller does not select a provider or model automatically when the LLM section is missing. Authentication saves a selection in the global agent configuration, which profiles can inherit.

For reasoning levels, adapter mappings, and behavior when effort is unset, see [Model effort](/docs/configuration/model-effort/).

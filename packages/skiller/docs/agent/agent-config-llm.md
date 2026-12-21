# LLM Adapter Implementation

User-facing provider configuration is documented in
[User LLM providers](https://skiller.run/docs/configuration/llm-providers/).
This document covers the implementation behind those provider definitions, not
the configuration file contract.

## Adapter resolution

`DefaultLLMClientResolver` in
`../../src/skiller/infrastructure/llm/default_llm_client_resolver.py` resolves a
typed provider definition into an implementation of the domain `LLMPort`.

| Provider definition | Implementation | Protocol |
| --- | --- | --- |
| `OpenAILLMProviderDefinition` | `openai/openai_llm_port.py`: `OpenAILLMPort` | OpenAI-compatible Chat Completions |
| `CodexLLMProviderDefinition` | `codex/responses_llm_port.py`: `ResponsesLLMPort` | Codex Responses |
| `BedrockLLMProviderDefinition` | `bedrock/converse_llm_port.py`: `ConverseLLMPort` | Amazon Bedrock Converse |

Implementation paths in the table are relative to
`packages/skiller/src/skiller/infrastructure/llm/`.

Provider names do not determine the transport: multiple providers can use the
same adapter. Catalog parsing produces the typed definitions used by the resolver.

## OpenAI-compatible adapter

Configuration reference: [OpenAI-compatible adapter](https://skiller.run/docs/configuration/openai-adapter/).

`OpenAILLMPort` uses the OpenAI SDK's `chat.completions.create` operation.
`OpenAIMapper` translates requests and responses, while
`OpenAIApiKeyDatasource` resolves the configured credential source before the
resolver constructs the port.

Provider-specific `options` are passed to the mapper as `extra_body`. Protocol
mapping and SDK access remain in infrastructure.

See [Chat Completions reasoning](https://skiller.run/docs/configuration/model-effort/#openai-compatible-adapter) for reasoning
parameter handling.

## Bedrock adapter

Configuration reference: [Bedrock adapter](https://skiller.run/docs/configuration/bedrock-adapter/).

`ConverseLLMPort` constructs a Boto3 session using the configured AWS profile
and creates a `bedrock-runtime` client. `BedrockMapper`,
`CollectConverseResponse`, and `ConverseMapper` handle request mapping, stream
collection, and response mapping respectively.

See [Bedrock thinking](https://skiller.run/docs/configuration/model-effort/#bedrock-adapter--anthropic) for reasoning-specific behavior.

## Codex adapter

Configuration reference: [Codex adapter](https://skiller.run/docs/configuration/codex-adapter/).

`ResponsesLLMPort` uses the Codex Responses protocol. The resolver supplies
`CodexMapper`, `ResponsesMapper`, `CollectCodexResponse`, and
`CodexTurnSessionManager` for protocol mapping, response collection, and turn
session handling.

`CodexCredentialsDatasource` loads and persists OAuth credentials; the port
handles token refresh. Credential contents are not part of the agent's LLM
selection configuration.

## Ollama adapter

Configuration reference: [Ollama adapter](https://skiller.run/docs/configuration/ollama-adapter/).

The prompt builder creates `OllamaLLMRequest` with an `OllamaLLMModelDefinition`.
The model carries token limits, sampling parameters and the optional effort
mapping. `OllamaMapper` translates messages, tools and response formats for the
native `/api/chat` endpoint. `OllamaLLMPort` owns external transport; the resolver
injects the provider URL, timeout and `keep_alive`.

The mapper sets `stream: false`. JSON Schema response formats send the schema
as `format`; JSON-object mode sends `"json"`. Local logging fields are never
sent to Ollama. Log probabilities are not implemented.

### Onboarding and recovery

The auth flow discovers models through `/api/tags`, `/api/ps` and `/api/show`,
excludes non-completion models, and prefers a loaded model. Discovery uses its
active context or a 32,768-token fallback. Existing per-model parameters and
effort mappings are preserved for models still installed. A trailing `/v1` is
removed by onboarding and the native transport boundary.

Configuration operations receive `--run-id` from `flow.run_id`. An exclusive
file lock serializes backup, configure, commit and restore. A pending directory
retains the owner run ID and backups between steps. Another backup attempt
cannot replace it, even for the same run; only the owner may configure, commit
or restore. Legacy backups also block setup rather than being overwritten.
Failed validation restores the backup.

The provider E2E is `packages/skiller/tests/e2e-provider/ollama_tool_usage.sh`.
Enable it with `RUN_OLLAMA_PROVIDER_E2E=1` and configure `OLLAMA_BASE_URL`.
Optional overrides are `OLLAMA_MODEL` and `SKILLER_RUNTIME_PYTHON`. It uses
temporary settings and requests a tool call without executing the tool,
installing models or starting services.

## Documentation boundary

Keep SDK behavior, protocol mapping, token refresh, and adapter internals here.
Maintain provider JSON examples, credential configuration, model lists, and
custom-provider instructions in the website's
[LLM providers reference](https://skiller.run/docs/configuration/llm-providers/)
instead of duplicating them locally.

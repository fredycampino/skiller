# Changelog

All notable changes to this project should be summarized here before a version is cut from a `feature/*` branch into `main`.

## Unreleased

## 0.1.0-beta.63 - 2026-12-31

### Added
- Use `oneshot` to request approval for a single shell command outside configured command or path restrictions without changing the agent profile.
- Review and approve or deny each request in Stui or with `skiller tool approve` and `skiller tool deny`.

## 0.1.0-beta.62 - 2026-12-30

### Added
- Authorize Codex over SSH or on a machine without a browser using a device code. Stui shows the URL and code in both the dialog and the transcript. Dismissing the dialog does not stop authorization.
- Expand `$VAR` and `${VAR}` in configured search paths. Skiller skips paths that reference missing or blank variables.
- Bundle `use-memory` instructions for maintaining project-specific memory across sessions.

### Changed
- Use `gpt-6-luna` by default when verifying Codex credentials.

## 0.1.0-beta.61 - 2026-12-30

### Changed
- Require a trailing slash for named instruction directories: `name` searches only for `name.md`, while `name/` loads the directory’s direct `*.md` files alphabetically. Both use packaged paths before configured `instruction_paths`, without falling back between file and directory types. Explicit file paths retain environment-variable expansion.
- Standardize bundled instructions with YAML metadata and updated guidance. Rename the following files under `apps/instructions/`; update flow references to the new instruction names. The three files in `dev-skiller/` are now loaded together through `instructions: ["dev-skiller/"]`.

| Previous path | New path |
| --- | --- |
| `assistant-first-agent.md` | `guide-first-agent.md` |
| `code-style.md` | `use-python-style.md` (generic rules); project-specific rules move to `dev-skiller/architecture.md` |
| `create-flows.md` | `use-flows.md` |
| `ddgs-use.md` | `use-ddgs.md` |
| `response-style.md` | `use-response-style.md` |
| `skiller-dev.md` | `dev-skiller/architecture.md` |
| `skiller-permissions.md` | `use-permission.md` |
| `skiller-user.md` | `use-skiller.md` |
| `skiller-website.md` | `dev-skiller/website.md` |
| `skiller-workflow.md` | `dev-skiller/workflow.md` |
| `solve-task-style.md` | `use-iterative-tasks.md` |

### Added
- Configure additional `instruction_paths`; new default runtime configuration files include empty `flow_paths` and `instruction_paths` lists.
- Support environment variables, home expansion, flow-relative paths, and `{{flow.dir}}` / `{{runtime.cwd}}` templates in request log destinations. Invalid destinations report `CONFIG_INVALID`; log write failures are silent and retried on subsequent requests.
- Add website documentation for harness system messages and instructions.
- Add `use-instructions.md` to explain instruction authoring, references, and runtime loading.

### Fixed
- Handle missing or empty environment variables in instruction file references as recoverable agent configuration errors (`CONFIG_INVALID`). Skip model execution and follow the step’s normal continuation without failing the run, as with missing or unreadable instruction files.

## 0.1.0-beta.60 - 2026-12-28

### Breaking Changes
- Remove `input receive --wait`; use `input wait <run_id> --after <sequence_after>` with an optional timeout. Input delivery now returns worker PID, dispatch UUID and the pre-delivery cursor, with structured error codes and messages. Remove the former `matched_runs`, `resumed_runs`, and `wait_results` fields; independent wait results expose the sequence bounds directly. Webhook and channel responses are unchanged.

### Added
- Support interrupting LLM generation before or during a request, stopping the isolated generation process without persisting partial responses.
- Execute process tools concurrently and support interrupting the active tool batch.

### Changed
- Reuse LLM clients in a child process during agent execution and release the process when the task finishes.

### Fixed
- Write refreshed Codex credentials atomically to preserve the existing credentials if generation is interrupted during a write.

### Documentation
- Update the agent loop contract for LLM and tool interruptions.

### Notes
- Includes PRs #208, #209, and #210.

## 0.1.0-beta.59 - 2026-12-23

### Changed
- Normalize model effort configuration to strict integers from 0 to 5, with zero selecting the first mapping value for Ollama, OpenAI-compatible, and Bedrock Anthropic adapters.
- Apply model-specific Codex reasoning effort and defaults in the adapter mapper, with levels 4 and 5 mapped to `max` instead of unsupported `ultra` or `persistent` values.
- Refresh the Codex model catalog, remove GPT-5.4/5.5, and record the published 1,050,000-token model context windows.

### Fixed
- Handle agent prompt file errors without failing runs.
- Route expired Codex credentials, or credentials without valid expiry metadata, back to authorization instead of treating them as ready.

### Documentation
- Separate model selection from model effort configuration and consolidate adapter configuration documentation on the website.

### Notes
- Includes PRs #204, #205, and #206.

## 0.1.0-beta.58 - 2026-12-04

### Notes
- Retry publication of the SQLite concurrency fixes, input wait sequence bounds, and agent usage queries included in 0.1.0-beta.57; its automatic tag creation failed because the release PR originated from a fork.
- No additional runtime changes since 0.1.0-beta.57.

## 0.1.0-beta.57 - 2026-12-04

### Added
- Add `skiller agent usage <run_id>` with optional exclusive `--after` and inclusive `--until` sequence filters for the first agent's persisted response usages.
- Include `sequence_after` and `sequence_until` in `input receive --wait` results to delimit the observed execution interval.

### Fixed
- Enable SQLite WAL and a native 60-second busy timeout to reduce reader/writer contention and keep observation and input waits active during transient database locks.
- Remove broad CLI query retries in favor of SQLite's native lock handling.

### Documentation
- Document agent usage queries and input wait sequence bounds, and update the inference metrics walkthrough.

### Notes
- Includes PR #201.

## 0.1.0-beta.56 - 2026-12-02

### Fixed
- Keep CLI run and input waits active across status and log query failures, retrying with a 60-second recovery timeout and reporting the original cause without changing run state or stopping workers.
- Restore the website favicon across the landing page, blog, and documentation.

### Documentation
- Add an Ollama inference metrics walkthrough and expand provider configuration guides.
- Improve website social previews, structured metadata, navigation, and crawler guidance.

### Notes
- Includes PRs #194, #195, #196, and #198.

## 0.1.0-beta.55 - 2026-11-25

### Added
- Propagate generation metrics alongside usage in assistant message events and final agent step output without database schema changes.
- Show muted generation speed per agent response in STUI, with inline speed for text-free tool-cycle messages.

### Changed
- Keep text-free assistant tool-cycle messages in the transcript and update footer usage and metrics from them.

### Documentation
- Separate runtime and agent event contracts, document optional generation metrics, and update references.

### Notes
- Includes PR #192.

## 0.1.0-beta.54 - 2026-11-24

### Added
- Add native Ollama inference with tool calls, per-model sampling and effort mapping, explicit context limits, and generation metrics retained in responses and native logs.
- Add Ollama onboarding with local or custom server connections, model discovery, validation, and run-owned configuration backups protected against concurrent setup attempts.
- Add an isolated Ollama QA launcher and adapter/provider end-to-end tests.

### Changed
- Present STUI authentication providers in a three-column table with muted headers and use the same provider priority in `/auth` and `/models`.
- Reorder first-launch provider setup, include OpenRouter, and keep a single final Configure later option.

### Fixed
- Ignore unsupported adapters and unknown providers without adapter definitions in user and environment provider catalogs before validating their fields, allowing supported providers to remain usable.

### Documentation
- Document the native Ollama adapter and add the website blog with the V100 cooling experiment.

### Notes
- Includes PRs #189 and #190.

## 0.1.0-beta.53 - 2026-11-21

### Added
- Add `skiller run --last` to reuse the latest waiting run for the resolved flow without starting a worker; fall back to normal run creation when no waiting run exists.

### Changed
- Make LM Studio onboarding explicitly offer a local connection, a custom server URL, or exit, with retries returning to connection selection.

### Documentation
- Add a guide for running LM Studio headlessly with `llmster` and `lms`.

### Notes
- Includes PRs #186 and #187.

## 0.1.0-beta.52 - 2026-11-14

### Fixed
- Send an explicit 128,000-token output limit for Bedrock requests when no model limit is configured, preserving explicit overrides.
- Handle Bedrock stream read timeouts as controlled LLM errors so agent steps continue through their configured next transition instead of failing the run.

### Changed
- Increase default request timeouts to 600 seconds for all built-in LLM providers.

### Notes
- Includes PRs #183 and #184.

## 0.1.0-beta.51 - 2026-11-03

### Added
- Add DeepSeek to the first-launch provider setup menu using the existing OpenAI-compatible authentication flow and preserving session continuation.

### Changed
- Use `deepseek-flash` as the default DeepSeek catalog model while retaining `deepseek-v4-pro` as an alternative.
- Simplify OpenAI-compatible provider setup instructions to a single API-key prompt heading.
- Automatically open the first-launch QA shell after a successful image build without resetting existing container data.

### Documentation
- Refresh the first-launch provider selection screenshot and getting-started instructions.
- Add website development instructions for the local server, consistent screenshot dimensions, isolated capture environments, and validation.

### Notes
- Includes PR #178.

## 0.1.0-beta.50 - 2026-11-02

### Fixed
- Remove redundant delayed state emissions on STUI resize that could try to render widgets after teardown. Views continue to handle their own resize rendering.
- Add regression coverage for narrow and wide layouts without resize-driven viewmodel state emissions.

### Documentation
- Restore the README Dependencies section with direct runtime dependencies grouped by capability, development tools, and build backend references.

### Notes
- Includes PR #176.

## 0.1.0-beta.49 - 2026-11-01

### Breaking changes
- Rename the following environment variables. **When upgrading, users who configure any of these variables must update their exported environment, deployment configuration, scripts, and applicable `.env.development` entries. The old names are no longer recognized; there are no compatibility aliases.**

  | Previous name | New name |
  | --- | --- |
  | `AGENT_DB_PATH` | `SKILLER_DB_PATH` |
  | `AGENT_RUNTIME_CONFIG_FILE` | `SKILLER_RUNTIME_CONFIG_FILE` |
  | `AGENT_PROVIDERS_FILE` | `SKILLER_AGENT_PROVIDERS_FILE` |
  | `AGENT_MINIMAX_API_KEY` | `SKILLER_MINIMAX_API_KEY` |
  | `AGENT_MOONSHOT_API_KEY` | `SKILLER_MOONSHOT_API_KEY` |
  | `AGENT_DEEPSEEK_API_KEY` | `SKILLER_DEEPSEEK_API_KEY` |

- The Bedrock E2E profile selector is also renamed from `AGENT_BEDROCK_PROFILE` to `SKILLER_BEDROCK_PROFILE`; this is a test setting, not a Runtime override.
- Existing provider configurations with an explicit `api_key_env` retain that user-defined reference. To adopt a renamed credential variable, update both the exported name and its `api_key_env` reference. Credential files are unaffected.
- Remove environment overrides for Runtime logs and webhook host/port, harness loop limits, and event-output truncation. Configure these through their Runtime or agent JSON sections instead. `.env.development` now reads only `SKILLER_DB_PATH` and `SKILLER_RUNTIME_CONFIG_FILE`.
- Remove MCP HTTP autostart through environment variables. HTTP MCP servers must already be running; HTTP connections and stdio process launching remain supported.

### Added
- Add a persistent Docker QA environment with Skiller installed through pipx for manual first-launch testing.

### Fixed
- Report the effective database path in `skiller config` without creating configuration, profiles, or databases.
- Detect STUI installation state through the Runtime configuration command instead of duplicated configuration readers and an obsolete local database fallback. Surface configuration failures without triggering onboarding.

### Changed
- Refresh the README with CLI, STUI, and webhook examples and clarify screenshot titles.
- Move E2E Runtime settings to explicit JSON configuration and update Bedrock provider checks to the current adapter contracts.
- Remove obsolete Bedrock and Codex diagnostic scripts and their exclusive tests.

### Notes
- Includes PR #174. Review the breaking changes above before upgrading.

## 0.1.0-beta.48 - 2026-10-31

### Added
- Add website references for supported LLM APIs, the OpenAI, Codex, and Bedrock adapters, model selection, harness loop limits, context settings, event output, and debug settings.
- Add a Harness tools section documenting tool selection, Shell and Files permissions, allowed path templates, and command path expansion.

### Changed
- Reorganize Configuration navigation into Runtime, LLM providers, and Agent harness, and add Harness tools as a top-level section.
- Replace duplicated local configuration guides with technical implementation references that link to the website.

### Notes
- Includes PR #172.
- Documentation only; runtime behavior is unchanged.

## 0.1.0-beta.47 - 2026-10-30

### Added
- Add website configuration references for Runtime, LLM providers, global agent settings, agent profiles, and custom LLM providers, with examples verified against the configuration contracts.

### Changed
- Centralize user-facing configuration documentation on the website and retain local adapter implementation references.
- Explicitly dispatch package publication after release tag creation, checking existing tags before reusing them.
- Separate package build and PyPI publication jobs, passing built artifacts to an OIDC-enabled publication job without rebuilding them.
- Restrict deployment permissions by job, pin workflow actions to immutable revisions, and isolate GitHub Pages build from deployment permissions.

### Notes
- Includes PRs #169 and #170.
- End-to-end publication against TestPyPI remains pending.

## 0.1.0-beta.46 - 2026-10-30

### Added
- Add a guided first-agent tutorial to Flows and website demos for custom agents, scoped GitHub MCP pull request automation, and webhook-triggered agents.
- Add a webhook agent E2E guide and an Ubuntu 26.04 / Python 3.14 first-install E2E that installs the wheel with pipx, injects MiniMax credentials at runtime, and verifies agent execution and shared storage across directories.

### Changed
- Refresh website onboarding, navigation, screenshots, provider logos, and landing-page documentation links; remove obsolete documentation and examples.
- Keep Flows in a continuous task loop and initialize its editable profile at `~/.skiller/settings/agent.flows.json` without replacing existing profiles.
- Default Runtime storage to `~/.skiller/runtime/global.db`, persist the path when no `AGENT_DB_PATH` override is defined, and preserve existing configuration. Existing databases are not moved or merged.
- Remove obsolete root-level skills and manual test prompts; relocate active flow fixtures into integration tests.

### Fixed
- Close SQLite connections deterministically after operations and initialization checks, preventing file-descriptor exhaustion during observation.
- Send the GitHub MCP repository parameter headers required to create pull requests through `@pr`.
- Publish initialized configuration files atomically and resolve the default `Settings()` database path under the user home.

### Notes
- Includes PR #166.

## 0.1.0-beta.45 - 2026-10-22

### Added
- Add optional `llm.effort` levels 1–5, mapped to reasoning effort in Chat Completions and to model-compatible adaptive thinking settings for Anthropic on Bedrock.
- Capture Bedrock reasoning text, signatures, and redacted blocks from Converse streams without exposing them as public response text.

### Changed
- Preserve the latest Bedrock assistant tool response in memory for continuation, keeping its reasoning blocks intact and outside the stable cached prefix. Continuation state does not survive process restarts.
- Refresh the provider catalog: add MiniMax M3.1 Flash, Claude Opus 5.5, and Haiku 5.5; retire MiniMax M2.5/M2.7, Kimi K2.7 Code, and Claude models older than 4.6. Existing selections of retired models must be updated.
- Migrate MiniMax E2E scenarios to M3 and M3.1 Flash and document reasoning configuration and tool permissions.

### Fixed
- Remove the shell command denylist while retaining configured command and path permission checks.

### Notes
- Includes PRs #163 and #164.

## 0.1.0-beta.44 - 2026-10-18

### Fixed
- Stop treating Codex model-access, network, and service verification failures as missing credentials. Check saved credentials locally before starting OAuth and preserve remote verification diagnostics, including streaming API errors.
- Add a `model` input to `auths/codex`, defaulting to `gpt-5.6-luna`. Use the selected model for the credential probe, temporary agent validation profile, and global selection committed after successful validation.
- Avoid trailing newlines in the model passed to the Codex verification API.

### Notes
- Includes PR #161.

## 0.1.0-beta.43 - 2026-10-12

### Added
- Add explicit per-agent profile selection through the YAML step's `config.file`. The selected JSON profile overrides global configuration by root section and replaces, rather than combines with, the conventional local profile.
- Support literal paths, absolute paths, `~`, `$NAME`, `${NAME}`, and variable concatenations in `config.file`, `system.file`, and file-based `instructions`. Relative paths resolve from the directory containing the flow YAML; external files are supported.
- Validate agent profile, system file, and instruction reference syntax in the flow checker without requiring environment variables or accessing files.

### Changed
- Resolve relative tool permission paths and `{{flow.dir}}` against the actual flow directory, independently of where the profile or inherited global configuration is stored.
- Require explicit shell path permissions for the flow directory and Runtime working directory. Empty path permissions no longer fall back to the working directory, and `shell.cwd` is resolved independently of the order of `allowed_paths`.
- Preserve only the automatic shell path permission for the Runtime Python executable, not the entire venv; Python is not automatically authorized in `allowed_commands`.
- Keep `instructions` as an ordered list of strings: slugs select packaged instructions, while all other references use the shared file path resolver. Classification occurs before environment expansion, with no fallback between packaged and file sources.
- Expand file-reference environment variables once from the Runtime environment, without shell execution, recursive expansion, or `{{...}}` templates. Explicit missing or invalid references fail instead of falling back; loaded system and instruction contents remain plain UTF-8 text.
- Prefer explicit `config.file` in bundled authoring instructions. Conventional flow-local `agent.json` discovery remains supported but is planned for deprecation; global `~/.skiller/settings/agent.json` remains supported.

### Fixed
- Apply the agent's selected profile consistently to execution, tools, context, statistics, and model operations. Model changes write to the selected profile when it contains `llm`, otherwise to global configuration; write failures never redirect to a different file.
- Allow the packaged Flows agent to read the Runtime venv explicitly while retaining workspace-only file writes.
- Align agent E2E scenarios with explicit workspace permissions and the current provider catalog, and remove an obsolete Codex continuation E2E test.
- Route MiniMax onboarding through the generic OpenAI-compatible authentication flow and remove the redundant provider-specific flow.
- Generate authentication validation profiles in `~/.skiller/settings/agent.tmp.json`, selected explicitly through `config.file`, instead of writing into the installed flow directory. Remove the temporary profile after successful commit or failed validation rollback; concurrent authentication runs are not supported.

### Removed
- Remove the Runtime process-wide `AGENT_AGENT_CONFIG_FILE` override in favor of per-step `config.file`, without a compatibility alias or migration mechanism.

### Notes
- These permission checks are not operating-system filesystem sandboxing. Retain the shell path expansion controls introduced in beta.42.
- Remove obsolete agent profile discovery and `AGENT_AGENT_CONFIG_FILE` handling from STUI installation-state checks. Startup remains database-driven: a missing runtime database starts onboarding; an existing database skips automatic onboarding.
- Includes PRs #158 and #159.

## 0.1.0-beta.42 - 2026-10-04

### Added
- Add a concise DDGS search and Markdown extraction guide to the Flows agent instructions.
- Add `tools.shell.expand_paths` to configure path expansion during static validation.

### Changed
- Disable static path expansion for declarative shell steps while preserving the original script and other policy checks.
- Disable thinking for the affected Bedrock configuration and replace Opus 5.5 with Opus 5 in the provider catalog.

### Fixed
- Avoid blocking shell steps because script-local variables are mistaken for empty environment variables.
- Distinguish dynamic path references from literal dollar signs, escaped references, and single-quoted paths when path expansion is disabled.

### Notes
- Dynamic paths are not statically resolved when `expand_paths` is disabled; this validation is not filesystem sandboxing.
- Includes PRs #155 and #156.

## 0.1.0-beta.41 - 2026-09-30

### Fixed
- Resolve the `flows` agent file permissions against the runtime workspace when the packaged flow is installed outside the project.
- Keep installed flow files read-only while allowing file writes inside the active workspace.

### Notes
- Includes PR #153.

## 0.1.0-beta.40 - 2026-09-30

### Added
- Add new Codex and Amazon Bedrock models to the built-in provider catalog.
- Add a tutorial for taking Textual screenshots of STUI screens.

### Changed
- Improve the README overview of Skiller concepts and capabilities.
- Expand shell commands before policy validation while preserving executable and path restrictions.

### Fixed
- Reject disallowed paths introduced through shell variables, home-directory expansion, or command substitution.

### Notes
- Includes PRs #148, #149, #150, and #151.

## 0.1.0-beta.39 - 2026-09-20

### Changed
- Refactor STUI screen rendering into dedicated state-aware views and snapshot-based refreshes.
- Keep transcript, footer, prompt, autocomplete, table, and action views stable when their state has not changed.
- Update STUI architecture and transcript documentation to describe view ownership and rendering behavior.

### Fixed
- Avoid redundant TUI view reconstruction while editing prompts, keeping Enter/input interactions responsive.

### Notes
- Includes PR #146.

## 0.1.0-beta.38 - 2026-09-10

### Added
- Add the `skiller observe <run_id>` command, which streams persisted runtime events for a run as JSON Lines (JSONL) until the run reaches a terminal status.
- Add `--after` and `--tail` options to control the observation cursor and the bounded initial event history.
- Emit a `wait` control frame for waiting runs, documenting input and webhook prompts.

### Changed
- Consume the new `observe` event stream in STUI instead of polling runtime events.
- Remove the STUI logs event observer and refresh events use case in favor of the observe adapter.

### Fixed
- Prioritize packaged and runtime working-directory flow paths over user-configured flow paths.
- Emit `RUN_FINISHED` when a run is cancelled so observers can close the stream.

### Notes
- Includes PRs #142 and #143.

## 0.1.0-beta.37 - 2026-09-07

### Added
- Add packaged flow path resolution so built-in flows can be addressed with `@` references.
- Add `skiller config` to display the effective runtime configuration as JSON.
- Open STUI with an initial flow when `skiller` receives an `@` reference directly.

### Changed
- Resolve simple `@` references using `<reference>.yaml` or `<reference>/<reference>.yaml`.
- Rename the packaged flows definition from `agent.yaml` to `flows.yaml`.
- Rename packaged auth and pull-request flow definitions inside their existing component directories to match their `@` references.
- Declare `{{runtime.cwd}}` in the packaged flows shell allowlist.

### Fixed
- Align STUI runtime-event payloads with the canonical `flow_path` contract.
- Restore YAML paths in the STUI `/runs` table after the `flow_path` migration.
- Show `CREATED`, `SUCCEEDED`, and `CANCELLED` runs with their real status in the STUI `/runs` table.
- Isolate configured-flow integration tests from the development runtime database.
- Normalize legacy bare flow names at the CLI boundary without changing STUI commands.
- Align bundled instructions with canonical `skiller run` references, direct paths, and detach behavior.
- Make the bundled `skiller-user.md` instructions the sole CLI quick guide and remove the obsolete CLI guide entry points.
- Use the portable `<path-docs>` reference for documentation links in bundled instructions.

### Notes
- Includes PR #140.

## 0.1.0-beta.36 - 2026-08-30

### Changed
- Reject creation of a run when another run is already waiting for the same webhook and key, reporting the existing run id and the `skiller delete <run_id>` recovery command.
- Normalize handled `skiller run` failures as minimal JSON errors with stable `code` and actionable `message` fields, including argument, initialization, missing-flow, webhook-conflict, worker, watch, and execution failures.

### Removed
- Remove the `skiller run --start-server` option; use the independent `skiller server start` command instead.

### Notes
- Includes PR #138.

## 0.1.0-beta.35 - 2026-08-27

### Added
- Add webhook header token authentication.

### Notes
- Includes PR #136.

## 0.1.0-beta.34 - 2026-08-26

### Added
- Add the skiller.run landing page and workflow examples.

### Changed
- Improve agent context and event handling in the TUI.
- Update provider configuration for max-token handling.

### Fixed
- Keep shell process failures recoverable and clean up process resources reliably.

### Notes
- Includes PRs #132 and #134.

## 0.1.0-beta.33 - 2026-08-23

### Changed
- Unify all LLM adapter ports (OpenAI, Bedrock, Codex) around a shared `FinishType` enum and typed response models.
- Replace the legacy `bedrock_llm_port` and `bedrock_streaming_port` with a single `converse_llm_port` using Bedrock Converse API.
- Replace the legacy `codex_llm_port` with `responses_llm_port` using typed response collection.
- Add per-adapter response collection layers (`collect_converse_response`, `collect_codex_response`) and typed response models.
- Introduce `request_error_mapper` for consistent error handling across all adapters.

### Added
- Add `FinishType` domain enum (`end_turn`, `tool_use`, `max_tokens`, `error`) for structured stop reason handling.
- Add `agent-llmresponse.md` documentation for the new LLM response model architecture.
- Add e2e adapter tests for Bedrock Converse, Codex Responses, and OpenAI ports.

### Removed
- Remove legacy `bedrock_llm_port.py`, `bedrock_streaming_port.py`, `codex_llm_port.py`, and `codex_mapper.py`.
- Remove `bedrock_stream_truncation_probe.py` QA script (replaced by converse-based testing).

### Notes
- Includes PR #129.

## 0.1.0-beta.32 - 2026-08-21

### Added
- Add the `skiller agent providers` CLI command backed by a new `ListLLMProviders` use case exposing name, source, adapter, and models per provider.
- Add the generic `auths/openai` flow to configure credentials for any OpenAI-compatible provider, and register the OpenRouter provider in the default catalog.
- TUI: resolve `/auth` flows dynamically from the runtime provider listing; `lmstudio`, `codex`, and `bedrock` keep dedicated flows while OpenAI-compatible providers route to `auths/openai --arg provider=<name>`.

### Fixed
- Fix the `provider payload missing adapter` error on the TUI models table by splitting strict parsers and port items for `/models` (no adapter) and `/auth` (adapter required).

### Notes
- Includes PR #127.

## 0.1.0-beta.31 - 2026-08-20

### Changed
- Refactor the LLM provider catalog configuration: per-adapter config models without silent defaults (`adapter_config.py` replaces `provider_catalog_schema.py`), with `max_output_tokens` now mandatory and validated (`> 0`, including Codex).
- Normalize the built-in `providers.json` catalog with explicit `enabled: true` and `max_output_tokens: 1024` for every provider.
- Support partial user and env-file overrides merged by provider name via `dataclasses.replace`, keeping provider definitions frozen.

### Added
- Document the required `enabled` and `max_output_tokens` fields in the agent LLM config guide.

### Notes
- Includes PR #125.

## 0.1.0-beta.30 - 2026-08-19

### Added
- Add Codex lite protocol support for `gpt-5.6-*` models with model capabilities resolution, turn session management (`x-codex-turn-state` replay), split general/lite request mappers, and sensitive state redaction in request logs.
- Add DeepSeek provider catalog entry via the OpenAI adapter (`deepseek-flash`, `deepseek-v4-pro`) with provider catalog coverage and an end-to-end tool-usage script.

### Removed
- Remove the legacy per-provider domain layer (model enums, provider configs, registry and defaults). `LLMModelDefinition` from the provider catalog is now the single model representation.

## 0.1.0-beta.29 - 2026-08-18

### Added
- Add agent context compaction events and TUI transcript rendering.

### Changed
- Improve context state handling and event propagation across the runtime and TUI.

### Notes
- Includes PR #120.

## 0.1.0-beta.28 - 2026-08-16

### Added
- Add `skiller input receive --wait` to remain attached until a resumed run reaches its next wait or finishes.

### Changed
- Update provider and agent end-to-end test coverage for the current runtime configuration.

### Fixed
- Prevent `input --wait` from returning on the previous waiting state by tracking subsequent runtime events.

### Notes
- Includes PR #118.

## 0.1.0-beta.27 - 2026-08-14

### Added
- Add persisted agent context state and context marker calculation.
- Propagate agent context and LLM usage through runtime and TUI event models.

### Changed
- Refine agent context management, usage mapping, and context-related documentation.

### Fixed
- Improve event transcript and log mapping for context and usage information.

### Notes
- Includes PR #115.

## 0.1.0-beta.26 - 2026-08-10

### Added
- Propagate agent usage and context through Stui events and transcript items.
- Project agent metrics for the footer from prompt usage and effective context data.

### Changed
- Render the Stui footer with the agent model, prompt tokens, cache tokens, and context capacity.

### Notes
- Includes PR #113.

## 0.1.0-beta.25 - 2026-08-09

### Added
- Add LLM usage tracking across agent context, provider integrations, and the TUI.
- Add Codex request logging and Bedrock prompt caching support.

### Changed
- Include Bedrock cache read and write tokens in prompt usage totals.

### Notes
- Includes PR #111.

## 0.1.0-beta.24 - 2026-08-05

### Added
- Add Moonshot LLM provider support with packaged auth flow and model metadata.
- Add Moonshot provider smoke coverage.

### Changed
- Update provider auth flows and TUI auth/autocomplete behavior for Moonshot support.
- Pass runtime and flow path template context through shell step execution.

### Notes
- Includes PR #108.

## 0.1.0-beta.23 - 2026-08-02

### Added
- Add `flow.run_id` and `runtime.python` template context values for flow-local helpers.
- Add a reusable quick guide for creating flows.

### Changed
- Reorganize the flows agent instructions and use packaged documentation paths in Skiller user guidance.

## 0.1.0-beta.22 - 2026-08-02

### Added
- Add the `skiller agent tools <run_id>` command to inspect agent tool configuration.
- Add reusable agent `instructions` and packaged built-in instruction guides.

### Changed
- Allow CI agent configuration to access the packaged `apps` path.
- Ask agents to reply in the user's standard language.

### Notes
- Includes PR #102, PR #103, and PR #104.

## 0.1.0-beta.21 - 2026-07-23

### Added
- Add agent context listing use case, service mapping, CLI/runtime exposure, and tests.

### Changed
- Persist and expose estimated context window tokens through agent context storage and request mapping.
- Update LM Studio auth and flow fixtures for current agent configuration.

### Notes
- Includes the agent context window handling update from PR #100.

## 0.1.0-beta.20 - 2026-07-13

### Added
- Add Bedrock streaming client support with request file logging.
- Add LM Studio auth fixture coverage.
- Add Codex 5.6 model entries.

### Changed
- Treat empty final Bedrock streaming events as non-fatal.
- Update agent model and auth fixtures.

### Removed
- Remove Claude Bedrock auth option from agent fixtures.

### Notes
- Includes PR #97 and PR #98.

## 0.1.0-beta.19 - 2026-07-01

### Added
- Add agent context compaction with persisted compact token deltas.
- Add agent context compaction configuration and pruning documentation.

### Changed
- Improve agent context window queries and SQLite indexes for compacted sessions.
- Refine STUI run resume/status rendering around active context windows.
- Pass Bedrock max token settings through provider requests.

### Notes
- Includes PR #93.

## 0.1.0-beta.18 - 2026-06-30

### Added
- Add compact agent context windows with persisted compact token deltas.
- Add agent context compaction configuration and pruning documentation.

### Changed
- Improve agent context window queries and SQLite indexes for compacted sessions.
- Refine STUI run resume/status rendering around active context windows.
- Pass Bedrock max token settings through provider requests.

### Notes
- Includes PR #93.

## 0.1.0-beta.17 - 2026-06-26

### Added
- Add LM Studio as an OpenAI-compatible provider with configured local model lists.
- Add provider-aware context and tool result limits for agent runs.

### Changed
- Reorganize LLM provider domain models and provider registry modules.
- Document provider-specific `agent.json` configuration, including LM Studio local model setup.

### Fixed
- Keep custom LM Studio model usage serialized as public model names in agent usage outputs.
- Improve LM Studio model validation errors for configured local model lists.

### Notes
- Includes PR #90 and PR #91.

## 0.1.0-beta.16 - 2026-06-22

### Added
- Add explicit flows agent JSON package data and tests.

### Changed
- Make agent configuration contracts explicit across config models, schemas, helpers, and docs.
- Refresh CLI, flow context, runtime database, and tool development documentation.

### Fixed
- Align agent event truncation and related tests with explicit config contracts.

### Notes
- Includes PR #88.

## 0.1.0-beta.15 - 2026-06-21

### Removed
- Remove bundled WhatsApp bridge and local pairing/process commands.
- Remove bundled Cloudflared tunnel support and related CLI/docs/tests.
- Remove distributed WhatsApp demo flows.

### Changed
- Keep channel ingress documented as generic local runtime ingress.
- Disable default outbound channel sender unless injected by a runtime build.

### Notes
- Includes PR #86.

## 0.1.0-beta.14 - 2026-06-17

### Added
- Add runtime and STUI model selection support.
- Add STUI resume event cursor support.

### Fixed
- Remove stale unsupported Codex model reference from agent config tests.

### Notes
- Includes PR #83.

## 0.1.0-beta.12 - 2026-06-17

### Added
- Add the STUI `/auth` command and onboarding flows for provider authentication.
- Add provider auth continuation and model browsing support.

### Changed
- Inject tool guidance into agent system prompts so agents see available tool parameters.
- Clarify files and shell tool contracts, including shell command/path constraints.
- Keep Codex auth temporary files outside the secrets directory.
- Improve STUI footer context token bar behavior.

### Notes
- Includes PR #80, PR #81, and PR #82.

## 0.1.0-beta.11 - 2026-06-12

### Added
- Add AWS Bedrock LLM provider support with onboarding and tool usage hints.

### Fixed
- Return invalid shell `cwd` paths as recoverable `policy_blocked` tool feedback instead of failing the agent step.

### Removed
- Stop tracking local runtime issue notes under `packages/skiller/docs/issues/`.

### Notes
- Includes PR #77 and PR #78.

## 0.1.0-beta.10 - 2026-06-11

### Changed
- Normalize STUI backgrounds and Markdown code block styling for more consistent terminal rendering.
- Improve STUI theme accent, warning, success, and error colors.

### Fixed
- Prevent stale agent interrupts after valid input resumes a waiting run.
- Accept `NOT_RUNNING` interrupt responses in STUI.
- Avoid overlapping STUI context sequence labels.

### Notes
- Includes PR #75.

## 0.1.0-beta.9 - 2026-06-10

### Added
- Add STUI session persistence so the console can resume the last active run.
- Add the installed package version to the STUI intro.

### Changed
- Replace the STUI agent context stats panel with a compact muted range bar.
- Refresh visible agent context stats alongside footer context updates.

### Notes
- Includes PR #73.

## 0.1.0-beta.8 - 2026-06-10

### Added
- Add a dedicated STUI footer context status view with compact token usage and capacity bar.

### Changed
- Make the STUI footer responsive across wide and narrow terminals.
- Keep footer context status separate from the Ctrl+T agent context stats panel.

### Notes
- Includes PR #71.

## 0.1.0-beta.7 - 2026-06-10

### Fixed
- Fix agent context window token accounting when the active context window moves.
- Move agent context table ownership into the runtime SQLite bootstrap.

### Notes
- Includes PR #69.

## 0.1.0-beta.6 - 2026-06-09

### Added
- Add `flow.dir` template support for flow-local helper files.
- Add Android simulator QA scripts for STUI testing.

### Changed
- Batch STUI transcript rendering to reduce refresh work.
- Update bundled auth flows to resolve helper scripts from the current flow directory.

### Notes
- Includes PR #67.

## 0.1.0-beta.5 - 2026-06-08

### Changed
- Refresh README introduction and Mono agent description.

### Fixed
- Handle interrupted tool calls and context-window limits more reliably.

### Notes
- Includes PR #64 and PR #65.

## 0.1.0-beta.4 - 2026-06-08

### Changed
- Migrate Codex auth from `codex-auth` agent to `auths/codex` callback flow.
- Replace device-code OAuth with local callback endpoint (`localhost:1455/auth/callback`).
- Update package description to "Skiller.run agentic workflows.".

### Removed
- Remove `codex-auth` agent and its associated agent configuration.

### Notes
- Includes PR #91.

## 0.1.0-beta.3 - 2026-06-07

### Added
- Add run action retrieval and projection support for STUI.
- Add cleanup resolution for terminal run flows.
- Add dedicated SQLite run and wait store ports backed by datasource modules.
- Add Minimax and Codex auth agent flows plus Mono system prompt support.

### Changed
- Refine notify action handling across runtime, CLI adapters, and STUI view models.
- Reorganize bundled agent configurations and flow documentation.
- Move agent step execution mapping into a dedicated application mapper.

### Fixed
- Improve recoverable agent LLM failure handling and shell command policy coverage.
- Keep run action state synchronized in the TUI transcript and console screen.

### Notes
- Includes PR #59 and PR #60.

## 0.1.0-beta.2 - 2026-06-03

### Added
- Add configurable LLM context windows for agent runs.
- Add run end actions.

### Changed
- Refine agent runtime event construction and context handling.

### Fixed
- Keep agent event publishing out of infrastructure while preserving typed runtime event payloads.
- Improve oversized tool result handling for agent context.

### Notes
- Includes PR #55, PR #56, and PR #57.

## 0.1.0-beta.1 - 2026-06-01

### Added
- Add notify action domain models, completion handling, and open-url action rendering in the TUI.
- Add live run snapshot sync events and TUI run-level notices for updated and failed snapshot syncs.
- Add run query/status support and runtime database model documentation.

### Changed
- Rename skill checker/readiness code and docs to flow checker/readiness terminology.
- Update notify, status, flow, event, and database documentation for current runtime contracts.

### Fixed
- Keep completed notify actions hidden after action done events.
- Align TUI action button and transcript rendering with the typed notify action contract.

### Notes
- First public beta release from the reset `0.1.0` version line.
- Includes PR #51 and PR #53.

## 1.0.0-beta.9 - 2026-05-30

### Added
- Add shell `allowed_paths` runtime configuration for multiple permitted roots.

### Changed
- Replace shell `workspace` configuration with `allowed_paths` across agents, docs, tests, and runtime policy.
- Normalize shell allowed paths to `Path` values before runtime policy validation.
- Update Kawa prompt catalog language from shell workspace boundaries to allowed paths.

### Fixed
- Preserve tool result data in agent prompts while keeping text as a human preview.
- Allow path-based executables such as `./.venv/bin/python` to pass shell allowlist validation by executable name.

### Removed
- Remove public shell `workspace` configuration.

### Notes
- Includes PR #46 and PR #47.

## 1.0.0-beta.8 - 2026-05-28

### Added
- Add typed LLM provider/model domain objects and provider selection wiring.
- Add flow-oriented documentation pages and move legacy skill docs under flows.

### Changed
- Refine LLM model mapping and provider configuration validation.
- Update CLI, runtime, config, event, and agent documentation for current flow terminology.

### Fixed
- Improve OpenAI mapper coverage and Kawa shell command configuration tests.

### Notes
- Includes PR #43 and PR #44.

## 1.0.0-beta.7 - 2026-05-27

### Added
- Add Codex/OpenAI Responses LLM client support.
- Add Codex credential handling and Kawa agent configuration.

### Changed
- Require explicit model/provider configuration for agent LLM requests.
- Update agent configuration, prompt, and tool execution flows for provider-backed clients.

### Fixed
- Improve OpenAI Responses mapping and Codex credential verification coverage.

### Notes
- Includes PR #41.

## 1.0.0-beta.6 - 2026-05-26

### Added
- Add Codex device-code and OpenAI local-callback credential flows.
- Add TUI/runtime notify URL actions with action completion handling.
- Add agent file tools and local agent JSON configuration support.

### Changed
- Split runtime orchestration into runs, agents, and waits application services.
- Extend webhook registration to typed GET/query and POST/body_json configurations.
- Move architecture and code-style guidance into package documentation.

### Fixed
- Verify Codex credentials through streaming Responses-compatible requests.
- Improve TUI transcript rendering for waiting webhooks, finished runs, and step errors.

### Notes
- Includes PR #37, PR #38, and PR #39.

## 1.0.0-beta.5 - 2026-05-21

### Notes
- Rework agent runtime onboarding (PR #35).

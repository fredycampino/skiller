from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TuiStrings:
    intro_title: str = "Skiller.run stui"
    intro_body: str = "Run agentics workflows."
    intro_hint: str = ""
    unsupported_input_message: str = (
        "Use /run <agent> to execute an agent, or /auth to configure auth."
    )
    runs_table_empty_message: str = "No runs yet. Use /run to execute your flows."
    runs_table_navigation_hint: str = "↑↓ · Enter · Esc"
    waiting_webhook_message: str = "Waiting webhook"
    tool_approval_title: str = "Allow one-time execution?"
    tool_approval_allow: str = "Allow"
    tool_approval_deny: str = "Deny"
    notify_action_done_label: str = "done"
    autocomplete_run_description: str = "Run an agentic flow"
    autocomplete_runs_description: str = "Show runs"
    autocomplete_auth_description: str = "Configure authentication"
    autocomplete_models_description: str = "Show models"
    models_table_help: str = "↑↓ select · ←→ switch table · Enter select · Esc close"
    models_table_no_provider_selected_message: str = "No provider selected"
    models_table_no_providers_message: str = "No providers available."
    models_table_no_models_message: str = "No models available."
    models_table_select_model_title: str = "Select a model"
    models_table_auth_required_template: str = "Run /auth {provider} to configure"
    models_table_no_models_for_provider_template: str = "{provider}: no models available"
    models_table_provider_configured_marker: str = "✓"
    models_table_active_model_marker: str = "●"
    auth_table_provider_header: str = "Provider"
    auth_table_adapter_header: str = "Adapter"
    auth_table_configured_header: str = "Configured"
    auth_table_help: str = "↑↓ select · Enter configure · Esc close"
    auth_table_no_providers_message: str = "No auth providers available."
    auth_unknown_provider_message: str = (
        "Unknown auth provider. Use /auth to list available providers, "
        "or /auth <provider> to configure one."
    )
    auth_providers_query_failed_message: str = (
        "Failed to load auth providers: {message}"
    )
    autocomplete_quit_description: str = "Exit the TUI"
    autocomplete_exit_description: str = "Exit the TUI"
    autocomplete_dev_description: str = "Show local debug state"
    agent_interrupted_notice: str = "Interrupted by user"
    agent_max_turns_exhausted_notice: str = "Turn limit reached"
    agent_config_invalid_notice_title: str = "Invalid agent config"
    agent_config_invalid_notice_template: str = "{title}\n\n{message}"
    agent_llm_request_failed_notice_title: str = "LLM request failed"
    agent_llm_request_failed_notice_template: str = "{title}\n\n{message}"
    agent_context_stats_title: str = "Agent Context"
    run_snapshot_updated_notice_template: str = "Run snapshot updated: {flow_path}"
    run_snapshot_failed_notice_template: str = "Run snapshot sync failed: {error}"
    run_model_updated_notice_template: str = "Model updated: {provider}/{model}"
    agent_context_compacted_notice_template: str = (
        "Context compacted: {estimated_request_tokens} → "
        "{estimated_request_compacted_tokens} tokens"
    )


DEFAULT_TUI_STRINGS = TuiStrings()

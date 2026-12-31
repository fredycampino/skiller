import argparse
import math
from importlib.metadata import PackageNotFoundError, version

from skiller.application.observations.models import MAX_OBSERVE_TAIL


def _non_negative_sequence(value: str) -> int:
    sequence = int(value)
    if sequence < 0:
        raise argparse.ArgumentTypeError("--after must be non-negative")
    return sequence


def _positive_timeout(value: str) -> float:
    timeout = float(value)
    if not math.isfinite(timeout) or timeout <= 0:
        raise argparse.ArgumentTypeError("--timeout must be finite and positive")
    return timeout


def _get_package_version() -> str:
    try:
        return version("skiller")
    except PackageNotFoundError:
        return "unknown"


class CliParserBuilder:
    def build(self) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(prog="skiller", description="Skiller Runtime CLI")
        parser.add_argument(
            "--version",
            action="version",
            version=f"%(prog)s {_get_package_version()}",
        )
        sub = parser.add_subparsers(dest="command", required=True)

        sub.add_parser(
            "config",
            help="Show the effective runtime configuration",
            description="Show the effective runtime configuration as JSON.",
        )

        run_parser = sub.add_parser(
            "run",
            help="Start a run with a flow",
            description="Start a run from a flow reference or a YAML file path.",
            epilog=(
                "References: @name, @group/name, ~/path, ./path, or an absolute path.\n"
                "Examples: skiller run @flows | skiller run @reportes/diario"
            ),
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        run_parser.add_argument(
            "flow_reference",
            nargs="?",
            help="Flow reference (@name, @group/name, ~path, ./path, or absolute path)",
        )
        run_parser.add_argument(
            "--file",
            dest="flow_file",
            help="Flow YAML path (deprecated compatibility alias for a direct path)",
        )
        run_parser.add_argument(
            "--last", action="store_true",
            help="Reuse the latest waiting run of this flow, otherwise start a new run",
        )
        run_parser.add_argument("--arg", action="append", default=[], help="Input pair key=value")
        run_parser.add_argument(
            "--logs",
            action="store_true",
            help="Include current run logs in the run response payload",
        )
        run_parser.add_argument(
            "--detach",
            action="store_true",
            help="Return after dispatching the worker without waiting for terminal status",
        )

        resume_parser = sub.add_parser("resume", help="Resume a waiting run")
        resume_parser.add_argument("run_id")

        delete_parser = sub.add_parser(
            "delete", help="Delete a run and all associated database rows"
        )
        delete_parser.add_argument("run_id")

        worker_parser = sub.add_parser("worker", help="Worker operations")
        worker_sub = worker_parser.add_subparsers(dest="worker_command", required=True)

        worker_start_parser = worker_sub.add_parser(
            "start",
            help="Prepare a CREATED run and launch the worker",
        )
        worker_start_parser.add_argument("run_id")

        worker_run_parser = worker_sub.add_parser("run", help="Execute a prepared run")
        worker_run_parser.add_argument("run_id")

        worker_resume_parser = worker_sub.add_parser("resume", help="Resume a WAITING run")
        worker_resume_parser.add_argument("run_id")

        tool_parser = sub.add_parser("tool", help="Respond to tool approval requests")
        tool_sub = tool_parser.add_subparsers(dest="tool_command", required=True)
        for decision in ("approve", "deny"):
            decision_parser = tool_sub.add_parser(
                decision, help=f"{decision.capitalize()} a single tool call"
            )
            decision_parser.add_argument("run_id")
            decision_parser.add_argument("approval_id")

        agent_parser = sub.add_parser("agent", help="Agent control operations")
        agent_sub = agent_parser.add_subparsers(dest="agent_command", required=True)
        agent_interrupt_parser = agent_sub.add_parser(
            "interrupt",
            help="Interrupt the current agent turn for a run",
        )
        agent_interrupt_parser.add_argument("run_id")
        agent_usage_parser = agent_sub.add_parser(
            "usage", help="List persisted usage for the first agent in a run"
        )
        agent_usage_parser.add_argument("run_id")
        agent_usage_parser.add_argument("--after", type=int)
        agent_usage_parser.add_argument("--until", type=int)
        agent_stats_parser = agent_sub.add_parser(
            "stats",
            help="Get persisted context stats for an agent in a run",
        )
        agent_stats_parser.add_argument("run_id")
        agent_stats_parser.add_argument("--agent", required=True)
        agent_context_parser = agent_sub.add_parser(
            "context",
            help="List the effective agent context window without payload content",
        )
        agent_context_parser.add_argument("run_id")
        agent_context_parser.add_argument("--agent", required=True)
        agent_models_parser = agent_sub.add_parser(
            "models",
            help="List agent model options for a run",
        )
        agent_models_parser.add_argument("run_id")
        agent_sub.add_parser(
            "providers",
            help="List the effective LLM provider catalog configuration",
        )
        agent_tools_parser = agent_sub.add_parser(
            "tools",
            help="Show effective tool configuration for the first agent in a run",
        )
        agent_tools_parser.add_argument("run_id")
        agent_model_parser = agent_sub.add_parser(
            "model",
            help="Select the active agent model for a run",
        )
        agent_model_parser.add_argument("run_id")
        agent_model_parser.add_argument("--provider", required=True)
        agent_model_parser.add_argument("--model", required=True)

        action_parser = sub.add_parser("action", help="Runtime action operations")
        action_sub = action_parser.add_subparsers(dest="action_command", required=True)
        action_done_parser = action_sub.add_parser(
            "done",
            help="Mark a notify action as done",
        )
        action_done_parser.add_argument("run_id")
        action_done_parser.add_argument("action_uid")

        status_parser = sub.add_parser("status", help="Get run status")
        status_parser.add_argument("run_id")

        runs_parser = sub.add_parser("runs", help="List recent runs")
        runs_parser.add_argument("--limit", type=int, default=20)
        runs_parser.add_argument("--status", action="append", default=[])

        logs_parser = sub.add_parser(
            "logs",
            help="List raw run events",
            description=(
                "List raw persisted runtime events for a run as JSON. "
                "This is not the user-facing transcript."
            ),
            epilog=(
                "Examples:\n"
                "  skiller logs <run_id>\n"
                "  skiller logs <run_id> --after <sequence>\n"
                "  skiller logs <run_id> --after <sequence> --limit 100\n\n"
                "Use status.last_event_sequence as the cursor for incremental reads. "
                "--after returns events with sequence greater than the provided cursor."
            ),
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        logs_parser.add_argument("run_id")
        logs_parser.add_argument(
            "--after",
            type=int,
            default=None,
            help="Return events with sequence greater than this cursor",
        )
        logs_parser.add_argument(
            "--limit",
            type=int,
            default=None,
            help="Maximum number of events to return",
        )

        observe_parser = sub.add_parser(
            "observe",
            help="Observe run events as a persistent JSONL stream",
            description=(
                "Observe persisted runtime events as a persistent JSONL stream "
                "until the run reaches a terminal status."
            ),
        )
        observe_parser.add_argument("run_id")
        observe_parser.add_argument(
            "--after",
            type=int,
            default=None,
            help="Last event sequence already known by the consumer",
        )
        observe_parser.add_argument(
            "--tail",
            type=int,
            default=None,
            help=f"Maximum initial event history (default: 100, maximum: {MAX_OBSERVE_TAIL})",
        )

        input_parser = sub.add_parser("input", help="Human input operations")
        input_sub = input_parser.add_subparsers(dest="input_command", required=True)

        input_wait_parser = input_sub.add_parser(
            "wait", help="Wait for the next run pause or completion",
        )
        input_wait_parser.add_argument("run_id")
        input_wait_parser.add_argument("--after", type=_non_negative_sequence, required=True)
        input_wait_parser.add_argument("--timeout", type=_positive_timeout, default=None)

        input_receive_parser = input_sub.add_parser(
            "receive",
            help="Receive human input into a waiting run",
        )
        input_receive_parser.add_argument("run_id", help="Run id")
        input_receive_parser.add_argument("--text", required=True, help="Input text")

        channel_parser = sub.add_parser("channel", help="Channel ingress operations")
        channel_sub = channel_parser.add_subparsers(dest="channel_command", required=True)

        channel_receive_parser = channel_sub.add_parser(
            "receive",
            help="Receive a channel message into the runtime",
        )
        channel_receive_parser.add_argument("channel", help="Channel name (e.g. whatsapp)")
        channel_receive_parser.add_argument("key", help="Channel correlation key")
        channel_receive_parser.add_argument(
            "--json", dest="json_inline", help="JSON payload string"
        )
        channel_receive_parser.add_argument("--json-file", help="Path to JSON payload file")
        channel_receive_parser.add_argument("--external-id", help="External message id")
        channel_receive_parser.add_argument(
            "--dedup-key",
            help="Stable deduplication key for idempotent channel delivery",
        )

        webhook_parser = sub.add_parser("webhook", help="Webhook operations")
        webhook_sub = webhook_parser.add_subparsers(dest="webhook_command", required=True)

        server_parser = sub.add_parser("server", help="Server operations")
        server_sub = server_parser.add_subparsers(dest="server_command", required=True)
        server_sub.add_parser("start", help="Start the local webhooks server")
        server_sub.add_parser("status", help="Show local webhooks server status")
        server_sub.add_parser("stop", help="Stop the local webhooks server")

        register_parser = webhook_sub.add_parser(
            "register",
            help="Register a webhook channel and generate its secret",
        )
        register_parser.add_argument("webhook", help="Webhook channel name")
        register_parser.add_argument(
            "--method",
            default="POST",
            choices=["GET", "POST"],
            help="HTTP method accepted by the webhook endpoint",
        )
        register_parser.add_argument(
            "--auth",
            default="signed",
            choices=["signed", "token", "none"],
            help="Webhook endpoint authentication mode",
        )
        register_parser.add_argument(
            "--payload-source",
            default="body_json",
            choices=["body_json", "query"],
            help="Where the webhook endpoint reads the event payload from",
        )
        register_parser.add_argument(
            "--token-header",
            help="Header carrying the webhook token when --auth token is selected",
        )

        secret_parser = webhook_sub.add_parser(
            "secret",
            help="Update a registered webhook secret from an environment variable",
        )
        secret_parser.add_argument("webhook", help="Webhook channel name")
        secret_parser.add_argument(
            "--secret-env",
            required=True,
            help="Name of the environment variable containing the new webhook secret",
        )

        webhook_sub.add_parser("list", help="List registered webhook channels")

        remove_parser = webhook_sub.add_parser(
            "remove", help="Remove a webhook channel registration"
        )
        remove_parser.add_argument("webhook", help="Webhook channel name")

        receive_parser = webhook_sub.add_parser(
            "receive",
            help="Receive a webhook payload into the runtime",
        )
        receive_parser.add_argument("webhook", help="Webhook channel (e.g. github-pr-merged)")
        receive_parser.add_argument("key", help="Webhook correlation key")
        receive_parser.add_argument("--json", dest="json_inline", help="JSON payload string")
        receive_parser.add_argument("--json-file", help="Path to JSON payload file")
        receive_parser.add_argument(
            "--dedup-key",
            help="Stable deduplication key for idempotent webhook delivery",
        )

        return parser

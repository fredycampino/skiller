import json
import os
from pathlib import Path
from typing import Mapping

from skiller.application.tools.shell.models import ShellToolRequest
from skiller.domain.tool.tool_contract import (
    ToolInput,
    ToolRequestResult,
    ToolResult,
    ToolResultStatus,
    ToolSchema,
)
from skiller.domain.tool.tool_process_model import ToolProcessOutput, ToolProcessRequest


class ShellHelperTool:
    def __init__(
        self,
        *,
        shell: str | None = None,
    ) -> None:
        self.shell = shell

    def schema(self, *, command_description: str, cwd_description: str) -> ToolSchema:
        return ToolSchema(
            value={
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": command_description,
                    },
                    "cwd": {
                        "type": "string",
                        "description": cwd_description,
                    },
                    "env": {
                        "type": "object",
                        "additionalProperties": {
                            "type": ["string", "number", "boolean", "object", "array", "null"],
                        },
                        "description": (
                            "Optional environment variables for the command. "
                            "Strings are passed unchanged; other JSON values are serialized."
                        ),
                    },
                    "timeout": {
                        "type": "integer",
                        "description": "Optional timeout in seconds.",
                    },
                },
                "required": ["command"],
                "additionalProperties": False,
            }
        )

    def request(self, input: ToolInput) -> ToolRequestResult[ShellToolRequest]:
        try:
            return ToolRequestResult.valid(
                ShellToolRequest(
                    command=input.require_string("command"),
                    cwd=input.optional_string("cwd"),
                    env=self._to_environment(input),
                    timeout=input.optional_number("timeout"),
                )
            )
        except ValueError as exc:
            return ToolRequestResult.invalid(str(exc))

    def call(self, request: ShellToolRequest) -> ToolProcessRequest:
        return ToolProcessRequest(
            command=[self._resolve_shell(), "-lc", request.command],
            cwd=request.effective_cwd if request.effective_cwd is not None else request.cwd,
            env=dict(request.env or {}),
            timeout=request.timeout,
        )

    def result(self, *, name: str, output: ToolProcessOutput) -> ToolResult:
        data = {
            "ok": output.exit_code == 0,
            "exit_code": output.exit_code,
            "stdout": output.stdout,
            "stderr": output.stderr,
        }
        return ToolResult(
            name=name,
            status=ToolResultStatus.COMPLETED,
            data=data,
            text=self._build_summary_text(output),
            error=None,
        )

    def _resolve_shell(self) -> str:
        if self.shell is not None:
            return self.shell

        env_shell = os.getenv("SHELL", "").strip()
        if env_shell and Path(env_shell).is_file() and os.access(env_shell, os.X_OK):
            return env_shell

        for candidate in ("/bin/bash", "/bin/sh"):
            path = Path(candidate)
            if path.is_file() and os.access(path, os.X_OK):
                return candidate

        raise RuntimeError("No executable shell found. Tried $SHELL, /bin/bash and /bin/sh")

    def _to_environment(self, input: ToolInput) -> dict[str, str] | None:
        raw_environment = input.args.get("env")
        if raw_environment is None:
            return None
        if not isinstance(raw_environment, Mapping):
            raise ValueError(f"Tool call '{input.tool_call_id}' requires object env")

        environment: dict[str, str] = {}
        for raw_name, raw_value in raw_environment.items():
            if not isinstance(raw_name, str) or not raw_name.strip():
                raise ValueError(
                    f"Tool call '{input.tool_call_id}' requires non-empty string keys in env"
                )
            environment[raw_name] = self._to_environment_value(
                tool_call_id=input.tool_call_id,
                name=raw_name,
                value=raw_value,
            )
        return environment

    def _to_environment_value(
        self,
        *,
        tool_call_id: str,
        name: str,
        value: object,
    ) -> str:
        if isinstance(value, str):
            return value

        try:
            return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Tool call '{tool_call_id}' requires JSON-serializable value for env '{name}'"
            ) from exc

    def _build_summary_text(self, output: ToolProcessOutput) -> str:
        stdout = output.stdout.strip()
        if stdout:
            return stdout
        if output.exit_code == 0:
            return "Command completed successfully."
        return output.stderr.strip() or f"Command failed with exit code {output.exit_code}."

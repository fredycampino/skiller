import os
from dataclasses import replace
from pathlib import Path
from typing import ClassVar, Mapping

from skiller.application.tools.shell.config import ShellToolRuntimeConfig
from skiller.application.tools.shell.helper_tool import ShellHelperTool
from skiller.application.tools.shell.models import ShellToolRequest
from skiller.application.tools.shell.policy import ShellCommandPolicy
from skiller.application.tools.shell.runtime_config_mapper import (
    ShellToolRuntimeConfigMapper,
)
from skiller.domain.tool.tool_contract import (
    ConfiguredTool,
    ProcessTool,
    ToolDefinition,
    ToolInput,
    ToolPolicy,
    ToolPolicyResult,
    ToolRequestResult,
    ToolResult,
    ToolRuntimeConfig,
    ToolSchema,
)
from skiller.domain.tool.tool_process_model import ToolProcessOutput, ToolProcessRequest


class ShellProcessTool(
    ToolDefinition[ShellToolRequest],
    ProcessTool[ShellToolRequest],
    ToolPolicy[ShellToolRequest],
    ConfiguredTool[ShellToolRuntimeConfig],
):
    name: ClassVar[str] = "shell"
    description: ClassVar[str] = (
        "Execute shell commands constrained by configured allowed_commands and allowed_paths."
    )

    def __init__(self, *, helper: ShellHelperTool) -> None:
        self.helper = helper

    def schema(self) -> ToolSchema:
        return self.helper.schema(
            command_description=(
                "Required. Executes a shell command. If it fails, "
                "the executable may not be in allowed_commands."
            ),
            cwd_description="Optional working directory inside allowed_paths.",
        )

    def to_runtime_config(
        self,
        raw: Mapping[str, object],
        *,
        base_path: Path,
    ) -> ShellToolRuntimeConfig:
        mapper = ShellToolRuntimeConfigMapper()
        return mapper.from_mapping(
            raw=raw,
            definition=type(self),
            base_path=base_path,
        )

    def request(self, input: ToolInput) -> ToolRequestResult[ShellToolRequest]:
        return self.helper.request(input)

    def policy(
        self,
        *,
        config: ToolRuntimeConfig | None,
        request: ShellToolRequest,
    ) -> ToolPolicyResult[ShellToolRequest]:
        if not isinstance(config, ShellToolRuntimeConfig):
            return ToolPolicyResult.blocked("Tool 'shell' requires shell runtime config")
        command_policy = ShellCommandPolicy(config=config)
        effective_environment = dict(os.environ)
        effective_environment.update(request.env or {})
        try:
            effective_cwd = command_policy.resolve_cwd(request.cwd)
            command_policy.validate_command(
                command=request.command,
                effective_cwd=effective_cwd,
                environment=effective_environment,
            )
        except ValueError as exc:
            return ToolPolicyResult.blocked(str(exc))
        return ToolPolicyResult.allowed(replace(request, effective_cwd=effective_cwd))

    def call(
        self,
        *,
        config: ToolRuntimeConfig | None,
        request: ShellToolRequest,
    ) -> ToolProcessRequest:
        if not isinstance(config, ShellToolRuntimeConfig):
            raise ValueError("Tool 'shell' requires shell runtime config")
        if not request.effective_cwd:
            cwd = ShellCommandPolicy(config=config).resolve_cwd(request.cwd)
            request = replace(request, effective_cwd=cwd)
        return self.helper.call(request)

    def result(self, output: ToolProcessOutput) -> ToolResult:
        return self.helper.result(name=self.name, output=output)

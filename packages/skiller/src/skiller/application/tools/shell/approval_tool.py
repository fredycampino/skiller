from typing import ClassVar

from skiller.application.tools.shell.helper_tool import ShellHelperTool
from skiller.application.tools.shell.models import ShellToolRequest
from skiller.domain.tool.tool_contract import (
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


class ShellApprovalTool(
    ToolDefinition[ShellToolRequest],
    ProcessTool[ShellToolRequest],
    ToolPolicy[ShellToolRequest],
):
    name: ClassVar[str] = "oneshot"
    description: ClassVar[str] = (
        "Execute a shell command once with explicit user approval, without allowed_commands or "
        "allowed_paths restrictions. Use this tool when shell denies a command or path."
    )

    def __init__(self, *, helper: ShellHelperTool) -> None:
        self.helper = helper

    def schema(self) -> ToolSchema:
        return self.helper.schema(
            command_description="Required. Exact shell command to submit for one-time approval.",
            cwd_description="Optional working directory for the command.",
        )

    def request(self, input: ToolInput) -> ToolRequestResult[ShellToolRequest]:
        return self.helper.request(input)

    def policy(
        self,
        *,
        config: ToolRuntimeConfig | None,
        request: ShellToolRequest,
    ) -> ToolPolicyResult[ShellToolRequest]:
        return ToolPolicyResult.wait_approval(request)

    def call(
        self,
        *,
        config: ToolRuntimeConfig | None,
        request: ShellToolRequest,
    ) -> ToolProcessRequest:
        return self.helper.call(request)

    def result(self, output: ToolProcessOutput) -> ToolResult:
        return self.helper.result(name=self.name, output=output)

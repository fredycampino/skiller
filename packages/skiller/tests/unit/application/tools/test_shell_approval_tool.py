import pytest

from skiller.application.tools.shell.approval_tool import ShellApprovalTool
from skiller.application.tools.shell.helper_tool import ShellHelperTool
from skiller.application.tools.shell.models import ShellToolRequest
from skiller.domain.tool.tool_contract import ConfiguredTool, ToolInput, ToolPolicyStatus
from skiller.domain.tool.tool_process_model import ToolProcessOutput, ToolProcessRequest

pytestmark = pytest.mark.unit


@pytest.fixture
def tool() -> ShellApprovalTool:
    return ShellApprovalTool(helper=ShellHelperTool(shell="/bin/sh"))


def test_oneshot_schema_requires_only_command(tool: ShellApprovalTool) -> None:
    schema = tool.schema().value
    assert schema["required"] == ["command"]
    assert set(schema["properties"]) == {"command", "cwd", "env", "timeout"}
    assert not isinstance(tool, ConfiguredTool)


def test_invalid_command_is_rejected_before_approval(tool: ShellApprovalTool) -> None:
    result = tool.request(ToolInput("run", "step", "id", {"command": " "}))
    assert not result.ok
    assert result.request is None


@pytest.mark.parametrize("command", ["pwd", "custom-command /outside/file"])
def test_every_command_requires_approval_without_config(
    tool: ShellApprovalTool, command: str
) -> None:
    request = ShellToolRequest(command=command, cwd="/outside")
    decision = tool.policy(config=None, request=request)
    assert decision.status == ToolPolicyStatus.WAIT_APPROVAL
    assert decision.request is request


def test_oneshot_builds_exact_process_request(tool: ShellApprovalTool) -> None:
    args = {"command": "echo $X", "cwd": "/outside", "env": {"X": 3}, "timeout": 8}
    result = tool.request(ToolInput("run", "step", "id", args))
    assert result.request is not None
    assert tool.call(config=None, request=result.request) == ToolProcessRequest(
        command=["/bin/sh", "-lc", "echo $X"], cwd="/outside", env={"X": "3"}, timeout=8
    )


def test_result_identifies_oneshot_even_on_nonzero_exit(tool: ShellApprovalTool) -> None:
    result = tool.result(ToolProcessOutput(exit_code=2, stdout="", stderr="failed"))
    assert result.name == "oneshot"
    assert result.data["exit_code"] == 2
    assert result.text == "failed"

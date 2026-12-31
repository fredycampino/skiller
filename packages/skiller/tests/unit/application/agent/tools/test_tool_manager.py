from pathlib import Path
from unittest.mock import Mock

import pytest

from skiller.application.agent.tools.tool_manager import (
    ToolManager,
    ToolPrepareFailure,
    ToolPrepareResult,
)
from skiller.application.agent.tools.tool_manager_model import AgentToolRequest
from skiller.application.tools.notify import NotifyToolRequest
from skiller.application.tools.shell import ShellProcessTool, ShellToolRequest
from skiller.application.tools.shell.config import ShellToolRuntimeConfig
from skiller.application.tools.shell.helper_tool import ShellHelperTool
from skiller.domain.agent.llm.model import LLMToolCall, LLMToolCallFunction
from skiller.domain.tool.tool_contract import (
    ToolDefinition,
    ToolInput,
    ToolRequestResult,
    ToolResult,
    ToolResultStatus,
    ToolRuntimeConfig,
    ToolSchema,
)
from skiller.domain.tool.tool_execution_model import ToolExecutionRequest

pytestmark = pytest.mark.unit


class _FakeCommandTool(ToolDefinition[ShellToolRequest]):
    name = "shell"
    description = "Fake shell tool"

    def __init__(
        self,
        *,
        result: ToolResult | None = None,
        error: Exception | None = None,
    ) -> None:
        self.result = result or ToolResult(
            name="shell",
            status=ToolResultStatus.COMPLETED,
            data={"ok": True, "exit_code": 0, "stdout": "ok", "stderr": ""},
            text="ok",
            error=None,
        )
        self.error = error
        self.run_calls: list[ShellToolRequest] = []

    def schema(self) -> ToolSchema:
        return ToolSchema(value={})

    def request(self, input: ToolInput) -> ToolRequestResult[ShellToolRequest]:
        return ToolRequestResult.valid(ShellToolRequest(command=input.require_string("command")))

    def run(
        self,
        *,
        config: ToolRuntimeConfig | None,
        request: ShellToolRequest,
    ) -> ToolResult:
        self.run_calls.append(request)
        if self.error is not None:
            raise self.error
        return self.result


class _BrokenPolicyTool(_FakeCommandTool):
    def policy(
        self,
        *,
        config: ToolRuntimeConfig | None,
        request: ShellToolRequest,
    ):
        _ = request
        raise RuntimeError("policy boom")


class _FakeNotifyTool(ToolDefinition[NotifyToolRequest]):
    name = "notify"
    description = "Fake notify tool"

    def __init__(
        self,
        *,
        result: ToolResult | None = None,
        error: Exception | None = None,
    ) -> None:
        self.result = result or ToolResult(
            name="notify",
            status=ToolResultStatus.COMPLETED,
            data={"message": "ok"},
            text="ok",
            error=None,
        )
        self.error = error
        self.run_calls: list[NotifyToolRequest] = []

    def schema(self) -> ToolSchema:
        return ToolSchema(value={})

    def request(self, input: ToolInput) -> ToolRequestResult[NotifyToolRequest]:
        return ToolRequestResult.valid(NotifyToolRequest(message=input.require_string("message")))

    def run(
        self,
        *,
        config: ToolRuntimeConfig | None,
        request: NotifyToolRequest,
    ) -> ToolResult:
        self.run_calls.append(request)
        if self.error is not None:
            raise self.error
        return self.result


def _request(
    *,
    tool: str = "shell",
    allowed_tools: list[str] | None = None,
    args: dict[str, object] | None = None,
    runtime_config: ToolRuntimeConfig | None = None,
) -> AgentToolRequest:
    return AgentToolRequest(
        run_id="run-1",
        step_id="support_agent",
        context_id="thread-1",
        turn_id="turn-1",
        tool_call_id="call-1",
        tool=tool,
        args=args or {"command": "pwd"},
        allowed_tools=allowed_tools or ["shell"],
        runtime_config=runtime_config,
    )


def test_router_prepares_allowed_tool_without_executing_it() -> None:
    command_tool = _FakeCommandTool()
    router = ToolManager([command_tool])

    result = router.prepare(_request())

    assert result.ok is True
    assert result.tool_name == "shell"
    assert result.error is None
    assert result.prepared is not None
    assert result.prepared.name == "shell"
    assert result.prepared.tool is command_tool
    assert result.prepared.request == ShellToolRequest(command="pwd")
    assert command_tool.run_calls == []


def test_router_prepares_process_tool_without_run_method() -> None:
    shell_tool = ShellProcessTool(helper=ShellHelperTool(shell="/bin/bash"))
    router = ToolManager([shell_tool])

    result = router.prepare(
        _request(
            runtime_config=ShellToolRuntimeConfig(
                definition=ShellProcessTool,
                allowed_paths=(Path.cwd(),),
            ),
        )
    )

    assert result.ok is True
    assert result.prepared is not None
    assert result.prepared.tool is shell_tool
    assert result.prepared.request == ShellToolRequest(
        command="pwd",
        effective_cwd=str(Path.cwd()),
    )


def test_router_executes_prepared_tool() -> None:
    command_tool = _FakeCommandTool()
    router = ToolManager([command_tool])
    prepared = router.prepare(_request()).prepared

    assert prepared is not None
    result = router.execute_direct_tool(prepared)

    assert result == command_tool.result
    assert command_tool.run_calls == [ShellToolRequest(command="pwd")]


def test_router_exposes_tool_definitions_in_allowlist_order() -> None:
    command_tool = _FakeCommandTool()
    notify_tool = _FakeNotifyTool()
    router = ToolManager([command_tool, notify_tool])

    definitions = router.get_tool_definitions(["notify", "shell"])

    assert definitions == [
        notify_tool,
        command_tool,
    ]


def test_router_prepare_rejects_tool_outside_allowlist() -> None:
    router = ToolManager([_FakeCommandTool()])

    result = router.prepare(_request(tool="notify", allowed_tools=["shell"]))

    assert result.ok is False
    assert result.error == ToolPrepareFailure.REQUEST_INVALID
    assert result.error_message == "Tool 'notify' is not allowed in this step"


def test_router_prepare_rejects_policy_blocked_tool() -> None:
    shell_tool = ShellProcessTool(helper=ShellHelperTool(shell="/bin/bash"))
    router = ToolManager([shell_tool])

    result = router.prepare(
        _request(
            args={"command": "cat /etc/passwd"},
            runtime_config=ShellToolRuntimeConfig(
                definition=ShellProcessTool,
                allowed_paths=(Path.cwd(),),
            ),
        )
    )

    assert result.ok is False
    assert result.error == ToolPrepareFailure.POLICY_BLOCKED
    assert result.error_message == "shell command path escapes allowed_paths: /etc/passwd"


def test_router_prepare_rejects_policy_exception() -> None:
    router = ToolManager([_BrokenPolicyTool()])

    result = router.prepare(_request())

    assert result.ok is False
    assert result.error == ToolPrepareFailure.POLICY_EXCEPTION
    assert result.error_message == "policy boom"


def test_router_prepare_rejects_allowed_but_unconfigured_tool_as_request_failure() -> None:
    router = ToolManager([])

    result = router.prepare(_request(tool="notify", allowed_tools=["notify"]))

    assert result.ok is False
    assert result.error == ToolPrepareFailure.REQUEST_INVALID
    assert result.error_message == "Tool 'notify' is not configured"


def test_router_dispatches_notify_tool() -> None:
    notify_tool = _FakeNotifyTool(
        result=ToolResult(
            name="notify",
            status=ToolResultStatus.COMPLETED,
            data={"message": "ok"},
            text="ok",
            error=None,
        )
    )
    router = ToolManager([notify_tool])

    prepared = router.prepare(
        _request(tool="notify", allowed_tools=["notify"], args={"message": "ok"})
    )

    assert prepared.prepared is not None
    result = router.execute_direct_tool(prepared.prepared)

    assert result == ToolResult(
        name="notify",
        status=ToolResultStatus.COMPLETED,
        data={"message": "ok"},
        text="ok",
        error=None,
    )
    assert notify_tool.run_calls == [NotifyToolRequest(message="ok")]


def test_router_rejects_mismatched_result_name() -> None:
    command_tool = _FakeCommandTool(
        result=ToolResult(
            name="notify",
            status=ToolResultStatus.COMPLETED,
            data={"ok": True, "exit_code": 0, "stdout": "ok", "stderr": ""},
            text="ok",
            error=None,
        )
    )
    router = ToolManager([command_tool])

    prepared = router.prepare(_request())

    assert prepared.prepared is not None
    result = router.execute_direct_tool(prepared.prepared)

    assert result == ToolResult(
        name="shell",
        status=ToolResultStatus.FAILED,
        data={},
        text=None,
        error="Agent tool 'shell' returned mismatched result name",
    )


def test_router_rejects_duplicate_tool_names() -> None:
    with pytest.raises(ValueError, match="configured more than once"):
        ToolManager(
            [
                _FakeCommandTool(),
                _FakeCommandTool(),
            ]
        )


def _batch_manager():
    manager = ToolManager(tools=[])
    manager.prepare = Mock()
    manager.prepare.return_value = ToolPrepareResult(ok=True, tool_name="shell", prepared=Mock())
    return manager


def _batch_request(calls):
    request = Mock(spec=ToolExecutionRequest)
    request.response = Mock(tool_calls=calls)
    request.turn_id = "turn-1"
    request.context = Mock(run_id="run", agent_id="agent", context_id="context")
    request.allowed_tools = ["shell"]
    request.runtime_configs = {}
    return request


def _call(arguments: str, call_id: str = "call-1", name: str = "shell") -> LLMToolCall:
    return LLMToolCall(
        id=call_id,
        function=LLMToolCallFunction(name=name, arguments_json=arguments),
    )


@pytest.mark.parametrize(
    "arguments, expected",
    [(' {"command": "pwd"} ', {"command": "pwd"}), ("", {}), ("{}", {})],
)
def test_prepare_calls_maps_arguments_and_configuration(arguments, expected):
    manager = _batch_manager()
    request = _batch_request([_call(arguments)])
    config = Mock(spec=ToolRuntimeConfig)
    request.runtime_configs = {"shell": config}
    calls = manager.prepare_calls(request)
    assert calls[0].args == expected
    assert calls[0].prepare_result is manager.prepare.return_value
    manager.prepare.assert_called_once_with(
        AgentToolRequest(
            run_id="run",
            step_id="agent",
            context_id="context",
            turn_id="turn-1",
            tool_call_id="call-1",
            tool="shell",
            args=expected,
            allowed_tools=["shell"],
            runtime_config=config,
        )
    )


@pytest.mark.parametrize("arguments", ["[]", "null", '"text"', "12", "true"])
def test_prepare_calls_rejects_non_objects(arguments):
    manager = _batch_manager()
    item = manager.prepare_calls(_batch_request([_call(arguments)]))[0]
    assert item.args is None
    assert item.prepare_result.error == ToolPrepareFailure.ARGUMENTS_INVALID
    assert item.prepare_result.error_message == "arguments must decode to a JSON object"
    manager.prepare.assert_not_called()


def test_prepare_calls_preserves_invalid_call_and_continues():
    manager = _batch_manager()
    calls = manager.prepare_calls(_batch_request([_call("{", "a", ""), _call("{}", "b")]))
    assert [item.tool_call_id for item in calls] == ["a", "b"]
    invalid = calls[0].prepare_result
    assert invalid.error == ToolPrepareFailure.ARGUMENTS_INVALID
    assert invalid.error_message.startswith("invalid JSON:")
    assert invalid.tool_name == ""
    manager.prepare.assert_called_once()
    assert manager.prepare.call_args.args[0].tool_call_id == "b"


@pytest.mark.parametrize(
    "failure,expected",
    [
        ("request_exception", ["a", "b"]),
        ("policy_exception", ["a", "b"]),
        ("request_invalid", ["a", "b", "c"]),
        ("policy_blocked", ["a", "b", "c"]),
    ],
)
def test_only_technical_failures_stop_preparation(failure, expected):
    manager = _batch_manager()
    success = manager.prepare.return_value
    manager.prepare.side_effect = [
        success,
        ToolPrepareResult(ok=False, tool_name="shell", error=ToolPrepareFailure(failure)),
        success,
    ]
    calls = manager.prepare_calls(_batch_request([_call("{}", key) for key in "abc"]))
    assert [item.tool_call_id for item in calls] == expected
    assert [call.args[0].tool_call_id for call in manager.prepare.call_args_list] == expected

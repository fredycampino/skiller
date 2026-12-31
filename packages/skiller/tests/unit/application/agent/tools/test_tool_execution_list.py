from dataclasses import replace
from unittest.mock import Mock

import pytest

from skiller.application.agent.tools.tool_execution_list import ToolExecutionList
from skiller.application.agent.tools.tool_execution_list_model import (
    ToolExecutionState,
)
from skiller.application.agent.tools.tool_manager import (
    PreparedTool,
    ToolCallRequest,
    ToolManager,
    ToolPrepareFailure,
    ToolPrepareResult,
)
from skiller.domain.run.steering_model import SteeringToolApprovalDecision, ToolApprovalDecision
from skiller.domain.tool.tool_contract import (
    ProcessTool,
    ToolPolicyStatus,
    ToolResult,
    ToolResultStatus,
)
from skiller.domain.tool.tool_execution_model import ToolExecutionStatus
from skiller.domain.tool.tool_process_model import (
    ToolProcessCompleted,
    ToolProcessHandle,
    ToolProcessOutput,
    ToolProcessRequest,
    ToolProcessStarted,
    ToolProcessStartFailed,
    ToolProcessTimedOut,
    ToolProcessWaitFailed,
)
from skiller.domain.tool.tool_process_port import ToolProcessPort

pytestmark = pytest.mark.unit


def _call(key, prepared):
    result = ToolPrepareResult(ok=True, tool_name=prepared.name, prepared=prepared)
    return ToolCallRequest(tool_call_id=key, args={}, prepare_result=result)


def _failure(code):
    result = ToolPrepareResult(
        ok=False, tool_name="shell", error=ToolPrepareFailure(code), error_message="detail"
    )
    return ToolCallRequest(tool_call_id="bad", args=None, prepare_result=result)


def _batch(*calls):
    return list(calls)


@pytest.fixture
def executions():
    return ToolExecutionList(Mock(spec=ToolProcessPort), Mock(spec=ToolManager), on_resolved=Mock())


@pytest.fixture
def shell():
    tool = Mock(spec=ProcessTool)
    tool.call.return_value = ToolProcessRequest(command=["pwd"], timeout=10)
    tool.result.return_value = ToolResult(
        name="shell", status=ToolResultStatus.COMPLETED, data={}, text="done", error=None
    )
    return PreparedTool(name="shell", tool=tool, request=Mock(), config=None)


@pytest.fixture
def process_batch(executions, shell):
    executions.build(_batch(_call("a", shell)), request=Mock(), on_error=Mock())
    executions.process_runner.popen.return_value = ToolProcessStarted(
        handle=ToolProcessHandle(id="a", pid=123)
    )
    return executions


def test_empty_batch_is_done(executions):
    executions.build(_batch(), request=Mock(), on_error=Mock())
    assert not executions.has_pending()
    assert executions.results().items == []


def test_missing_prepared_tool_never_dispatches(executions):
    result = ToolPrepareResult(ok=True, tool_name="shell")
    executions.build(
        _batch(ToolCallRequest(tool_call_id="bad", args={}, prepare_result=result)),
        request=Mock(),
        on_error=Mock(),
    )
    with pytest.raises(ValueError, match="no prepared tool"):
        executions.run_next(Mock())
    executions.process_runner.popen.assert_not_called()
    executions.tool_manager.execute_direct_tool.assert_not_called()


@pytest.mark.parametrize("code", ["request_invalid", "policy_blocked"])
def test_correctable_failure_becomes_tool_feedback(executions, code):
    executions.build(_batch(_failure(code)), request=Mock(), on_error=Mock())
    assert not executions.has_idle()
    assert not executions.has_pending()
    result = executions.items[0].tool_result
    assert result.status == ToolResultStatus.FAILED
    assert result.data == {"error": code}
    assert result.error == "detail"
    assert executions.results().items[0].status == ToolExecutionStatus.EXECUTED


@pytest.mark.parametrize(
    "code,expected",
    [
        ("arguments_invalid", "invalid"),
        ("request_exception", "request_exception"),
        ("policy_exception", "policy_exception"),
    ],
)
def test_invalid_or_technical_failure_returns_detail(executions, code, expected):
    executions.build(_batch(_failure(code)), request=Mock(), on_error=Mock())
    results = executions.results()
    assert not executions.has_pending()
    (result,) = results.items
    assert result.status == ToolExecutionStatus(expected)
    assert result.error_message == "detail"
    results.items.clear()
    assert executions.results().items == [result]


def test_running_process_prevents_reset(process_batch):
    process_batch.run_next(Mock())
    with pytest.raises(ValueError, match="running"):
        process_batch.build(_batch(), request=Mock(), on_error=Mock())
    assert process_batch.items[0].process.pid == 123


def test_invalid_process_request_never_starts(process_batch, shell):
    shell.tool.call.side_effect = ValueError("bad request")
    process_batch.run_next(Mock())
    process_batch.process_runner.popen.assert_not_called()
    result = process_batch.items[0].tool_result
    assert result.data == {"error": "process_request_failed"}
    assert result.error == "bad request"


def test_start_failure_never_polls(process_batch):
    process_batch.process_runner.popen.return_value = ToolProcessStartFailed(error="start failed")
    process_batch.run_next(Mock())
    process_batch.update(Mock())
    process_batch.process_runner.poll_result.assert_not_called()
    assert process_batch.items[0].tool_result.data == {"error": "process_start_failed"}
    assert not process_batch.has_pending()


def test_wait_failure_returns_process_error(process_batch):
    process_batch.process_runner.poll_result.return_value = ToolProcessWaitFailed("wait failed")
    process_batch.run_next(Mock())
    process_batch.update(Mock())
    result = process_batch.items[0].tool_result
    assert result.status == ToolResultStatus.FAILED
    assert result.data == {"error": "process_wait_failed"}
    assert result.error == "wait failed"


def test_timeout_uses_absolute_deadline(process_batch, monkeypatch):
    monkeypatch.setattr(
        "skiller.application.agent.tools.tool_execution_list.time.monotonic", lambda: 100
    )
    runner = process_batch.process_runner
    runner.poll_result.return_value = ToolProcessTimedOut()
    process_batch.run_next(Mock())
    process_batch.update(Mock())
    runner.poll_result.assert_called_once_with(runner.popen.return_value.handle, deadline=110)
    result = process_batch.items[0].tool_result
    assert result.status == ToolResultStatus.TIMEOUT
    assert result.data == {"error": "timeout", "timeout": 10}


def test_mixed_batch_dispatches_once_and_exposes_only_ready_results(executions, shell):
    direct = PreparedTool(name="files", tool=object(), request=Mock(), config=None)
    manager = executions.tool_manager
    manager.execute_direct_tool.return_value = ToolResult(
        name="files", status=ToolResultStatus.FAILED, data={}, text=None, error="read failed"
    )
    runner = executions.process_runner
    runner.popen.return_value = ToolProcessStarted(handle=ToolProcessHandle(id="p", pid=123))
    executions.build(
        _batch(_failure("arguments_invalid"), _call("process", shell), _call("direct", direct)),
        request=Mock(),
        on_error=Mock(),
    )
    executions.update(Mock())
    runner.poll_result.assert_not_called()
    assert executions.has_idle() or executions.has_pending()
    assert [r.tool_call_id for r in executions.results().items] == ["bad"]
    started = Mock()
    while executions.has_idle():
        executions.run_next(started)
    executions.run_next(started)
    assert [call.args[0] for call in started.call_args_list] == executions.items[1:]
    runner.popen.assert_called_once()
    manager.execute_direct_tool.assert_called_once_with(direct)
    assert executions.items[1].status == ToolExecutionState.RUNNING
    assert executions.items[2].tool_result.error == "read failed"
    assert [r.tool_call_id for r in executions.results().items] == ["bad", "direct"]


def test_processes_finish_out_of_order_but_results_keep_call_order(executions, shell):
    runner = executions.process_runner
    shell.tool.call.return_value = ToolProcessRequest(command=["pwd"])
    handles = [ToolProcessHandle(id=str(index), pid=index + 100) for index in range(3)]
    runner.popen.side_effect = [ToolProcessStarted(handle=handle) for handle in handles]
    executions.build(
        _batch(*[_call(handle.id, shell) for handle in handles]),
        request=Mock(),
        on_error=Mock(),
    )
    completed = Mock()
    while executions.has_idle():
        executions.run_next(Mock())
    assert runner.popen.call_count == 3
    runner.poll_result.assert_not_called()
    runner.wait.assert_not_called()
    done = ToolProcessCompleted(ToolProcessOutput(exit_code=0, stdout="done", stderr=""))
    runner.poll_result.side_effect = [None, done, None]
    executions.update(completed)
    assert executions.has_idle() or executions.has_pending()
    assert [result.tool_call_id for result in executions.results().items] == ["1"]
    runner.poll_result.side_effect = [done, done]
    executions.update(completed)
    assert not executions.has_pending()
    assert [result.tool_call_id for result in executions.results().items] == ["0", "1", "2"]
    executions.update(completed)
    assert [call.args[0].call.tool_call_id for call in completed.call_args_list] == ["1", "0", "2"]
    assert not executions.has_pending()
    assert shell.tool.result.call_count == 3
    assert runner.poll_result.call_count == 5
    assert executions.items[1].tool_result is shell.tool.result.return_value


def test_direct_only_delivers_once_after_launch(executions):
    direct = PreparedTool(name="files", tool=object(), request=Mock(), config=None)
    request = Mock()
    executions.build(_batch(_call("a", direct)), request=request, on_error=Mock())
    manager = executions.tool_manager
    started = Mock()
    manager.attach_mock(started, "started")
    executions.run_next(started)
    started.assert_called_once_with(executions.items[0])
    assert [entry[0] for entry in manager.mock_calls] == ["started", "execute_direct_tool"]
    assert not executions.has_idle()
    assert executions.has_pending()
    completed = Mock()
    executions.update(completed)
    executions.update(completed)
    completed.assert_called_once_with(executions.items[0])
    assert not executions.has_pending()
    executions.process_runner.poll_result.assert_not_called()


def test_running_process_keeps_polling_without_redelivering_invalid_call(executions, shell):
    runner = executions.process_runner
    runner.popen.return_value = ToolProcessStarted(handle=ToolProcessHandle(id="a", pid=123))
    runner.poll_result.return_value = None
    executions.build(
        _batch(_failure("arguments_invalid"), _call("a", shell)),
        request=Mock(),
        on_error=Mock(),
    )
    executions.run_next(Mock())
    completed = Mock()
    executions.update(completed)
    executions.update(completed)
    completed.assert_not_called()
    assert executions.has_pending()
    assert runner.poll_result.call_count == 2


def test_build_notifies_each_failure_and_stops_on_technical_error(executions, shell):
    callback = Mock()
    request = Mock()
    ok = executions.build(
        _batch(
            _failure("arguments_invalid"),
            _call("first", shell),
            _failure("policy_exception"),
            _call("last", shell),
        ),
        request=request,
        on_error=callback,
    )
    assert ok is False
    assert [item.call.tool_call_id for item in executions.items] == ["bad", "first", "bad"]
    assert [call.args[0] for call in callback.call_args_list] == [
        executions.items[0],
        executions.items[2],
    ]
    executions.update(Mock())
    assert callback.call_count == 2
    assert all(item.request is request for item in executions.items)


def test_build_continues_after_correctable_errors(executions, shell):
    callback = Mock()
    request = Mock()
    ok = executions.build(
        _batch(_failure("request_invalid"), _failure("policy_blocked"), _call("ok", shell)),
        request=request,
        on_error=callback,
    )
    assert ok is True
    assert callback.call_count == 2
    assert executions.has_idle()
    assert not executions.has_pending()


def test_cancel_stops_active_processes_without_republishing_or_starting_idle(executions, shell):
    runner = executions.process_runner
    handles = [ToolProcessHandle(id=key, pid=100 + i) for i, key in enumerate("abc")]
    runner.popen.side_effect = [ToolProcessStarted(handle=h) for h in handles]
    request = Mock()
    executions.build([_call(key, shell) for key in "abcd"], request=request, on_error=Mock())
    for _ in handles:
        executions.run_next(Mock())
    runner.poll_result.side_effect = [
        ToolProcessCompleted(ToolProcessOutput(exit_code=0, stdout="done", stderr="")),
        None,
        None,
    ]
    published = Mock()
    executions.update(published)
    published.assert_called_once_with(executions.items[0])
    cancelled = Mock()
    results = executions.cancel(cancelled)
    assert [call.args[0] for call in runner.terminate.call_args_list] == handles[1:]
    cancelled.assert_called_once_with(request, executions.items[1:])
    assert [item.tool_call_id for item in results.items] == list("abc")
    assert [item.status for item in results.items] == [
        ToolExecutionStatus.EXECUTED,
        ToolExecutionStatus.INTERRUPTED,
        ToolExecutionStatus.INTERRUPTED,
    ]
    assert not executions.has_idle()
    assert not executions.has_pending()
    executions.cancel(cancelled)
    cancelled.assert_called_once()


def test_cancel_delivers_pending_direct_result_and_signals_turn_interrupt(executions):
    direct = PreparedTool(name="files", tool=object(), request=Mock(), config=None)
    request = Mock(turn_id="turn")
    executions.build([_call("a", direct)], request=request, on_error=Mock())
    executions.run_next(Mock())
    cancelled = Mock()
    results = executions.cancel(cancelled)
    cancelled.assert_called_once_with(request, executions.items)
    assert results.executed_count() == 1
    assert results.is_interrupted()
    executions.process_runner.terminate.assert_not_called()


def test_approvals_route_by_id_and_only_first_decision_counts(executions, shell):
    prepared = replace(shell, policy_status=ToolPolicyStatus.WAIT_APPROVAL)
    executions.build([_call("a", prepared), _call("b", prepared)], request=Mock(), on_error=Mock())
    executions.run_next(Mock())
    executions.run_next(Mock())
    first, second = executions.items
    assert first.approval_id != second.approval_id
    assert executions.has_pending()
    shell.tool.call.assert_not_called()
    approve = SteeringToolApprovalDecision(second.approval_id, ToolApprovalDecision.APPROVE)
    executions.approvals([approve, approve])
    assert first.status == ToolExecutionState.WAIT_APPROVAL
    assert second.status == ToolExecutionState.RUNNING
    deny = SteeringToolApprovalDecision(first.approval_id, ToolApprovalDecision.DENY)
    executions.approvals([deny, replace(deny, decision=ToolApprovalDecision.APPROVE), approve])
    assert first.tool_result.status == ToolResultStatus.FAILED
    assert not executions.has_pending_approvals()
    executions.process_runner.popen.assert_called_once()
    assert executions.on_resolved.call_count == 2

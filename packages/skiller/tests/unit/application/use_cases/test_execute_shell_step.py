import sys
from pathlib import Path

import pytest

from skiller.application.tools.shell import ShellProcessTool
from skiller.application.tools.shell.helper_tool import ShellHelperTool
from skiller.application.use_cases.execute.execute_shell_step import ExecuteShellStepUseCase
from skiller.domain.run.run_context_model import RunContext
from skiller.domain.run.run_model import RunStatus
from skiller.domain.run.steering_model import SteeringItem, SteeringItemType, SteeringStepInterrupt
from skiller.domain.step.current_step_model import CurrentStep
from skiller.domain.step.step_execution_model import ShellOutput
from skiller.domain.step.step_execution_result_model import StepExecutionStatus
from skiller.domain.step.step_type import StepType
from skiller.domain.tool.tool_process_model import (
    ToolProcessCompleted,
    ToolProcessHandle,
    ToolProcessInterrupted,
    ToolProcessOutput,
    ToolProcessRequest,
    ToolProcessStarted,
    ToolProcessStartFailed,
    ToolProcessStartResult,
    ToolProcessTimedOut,
    ToolProcessWait,
    ToolProcessWaitFailed,
    ToolProcessWaitResult,
)

pytestmark = pytest.mark.unit


class _FakeStore:
    def __init__(self) -> None:
        self.updated: list[dict[str, object]] = []
        self._run: object | None = None

    def update_run(self, run_id: str, *, status=None, current=None, context=None) -> None:  # noqa: ANN001
        self.updated.append(
            {
                "run_id": run_id,
                "status": status,
                "current": current,
                "context": context,
            }
        )

    def get_run(self, run_id: str) -> object:
        if self._run is None:
            self._run = _build_run()
        return self._run


class _FakeProcessRunner:
    def __init__(
        self,
        *,
        output: ToolProcessOutput | None = None,
        start_result: ToolProcessStartResult | None = None,
        wait_result: ToolProcessWaitResult | None = None,
    ) -> None:
        self.output = output or ToolProcessOutput(
            exit_code=0,
            stdout="hello\n",
            stderr="",
        )
        self.start_result = start_result
        self.wait_result = wait_result
        self.requests: list[ToolProcessRequest] = []
        self.terminated: list[ToolProcessHandle] = []
        self.interrupt_signal_seen = False

    def popen(self, request: ToolProcessRequest) -> ToolProcessStartResult:
        self.requests.append(request)
        return self.start_result or ToolProcessStarted(
            handle=ToolProcessHandle(id="process-1", pid=1234)
        )

    def write(self, handle: ToolProcessHandle, payload: str) -> None:
        _ = handle, payload

    def poll(self, handle: ToolProcessHandle) -> int | None:
        _ = handle
        return self.output.exit_code

    def read(self, handle: ToolProcessHandle) -> ToolProcessOutput:
        _ = handle
        return self.output

    def terminate(self, handle: ToolProcessHandle) -> None:
        self.terminated.append(handle)

    def wait(
        self,
        request: ToolProcessWait,
    ) -> ToolProcessWaitResult:
        if request.interrupt is not None:
            self.interrupt_signal_seen = True
            if request.interrupt.signal.is_interrupted(request.interrupt.run_id):
                return ToolProcessInterrupted()
        return self.wait_result or ToolProcessCompleted(output=self.output)


class _FakeAgentSteeringStore:
    def __init__(self, *, interrupted: bool = False) -> None:
        self.interrupted = interrupted
        self.popped: list[tuple[str, SteeringItemType]] = []

    def append(self, run_id: str, item: SteeringItem) -> None:
        _ = run_id, item

    def pop(self, run_id: str, item_type: SteeringItemType) -> list[SteeringItem]:
        self.popped.append((run_id, item_type))
        if self.interrupted:
            return [SteeringStepInterrupt()]
        return []


class _FakeFlowRunner:
    def __init__(self, flow_dir: Path) -> None:
        self.flow_dir = flow_dir

    def resolve_flow_dir(self, flow_path: Path) -> Path:
        assert flow_path == Path("moonshot.yaml")
        return self.flow_dir


def _build_use_case(
    *,
    store: _FakeStore | None = None,
    process_runner: _FakeProcessRunner | None = None,
    agent_steering_store: _FakeAgentSteeringStore | None = None,
    flow_runner: _FakeFlowRunner | None = None,
) -> ExecuteShellStepUseCase:
    return ExecuteShellStepUseCase(
        store=store or _FakeStore(),
        shell_tool=ShellProcessTool(helper=ShellHelperTool(shell="/bin/bash")),
        process_runner=process_runner or _FakeProcessRunner(),
        agent_steering_store=agent_steering_store or _FakeAgentSteeringStore(),
        flow_runner=flow_runner or _FakeFlowRunner(Path.cwd().resolve()),
    )


def test_execute_shell_step_moves_current_to_explicit_next() -> None:
    store = _FakeStore()
    process_runner = _FakeProcessRunner()
    use_case = _build_use_case(store=store, process_runner=process_runner)
    context = RunContext(inputs={}, step_executions={})

    result = use_case.execute(
        CurrentStep(
            run_id="run-1",
            step_index=0,
            step_id="run_tests",
            step_type=StepType.SHELL,
            step={
                "command": "printf hello",
                "cwd": ".",
                "env": {"FOO": "bar"},
                "timeout": 30,
                "check": True,
                "next": "done",
            },
            context=context,
        )
    )

    assert result.status == StepExecutionStatus.NEXT
    assert result.next_step_id == "done"
    assert result.execution is not None
    assert result.execution.output == ShellOutput(
        text="hello",
        ok=True,
        exit_code=0,
        stdout="hello\n",
        stderr="",
    )
    assert process_runner.requests == [
        ToolProcessRequest(
            command=["/bin/bash", "-lc", "printf hello"],
            cwd=str(Path.cwd().resolve()),
            env={"FOO": "bar"},
            timeout=30,
        )
    ]
    assert context.step_executions["run_tests"] == result.execution
    assert store.updated == [
        {
            "run_id": "run-1",
            "status": RunStatus.RUNNING,
            "current": "done",
            "context": context,
        }
    ]


def test_execute_shell_step_marks_completed_when_next_is_missing() -> None:
    store = _FakeStore()
    use_case = _build_use_case(store=store)
    context = RunContext(inputs={}, step_executions={})

    result = use_case.execute(
        CurrentStep(
            run_id="run-1",
            step_index=0,
            step_id="run_tests",
            step_type=StepType.SHELL,
            step={"command": "printf hello"},
            context=context,
        )
    )

    assert result.status == StepExecutionStatus.COMPLETED
    assert result.next_step_id is None
    assert result.execution is not None
    assert result.execution.output == ShellOutput(
        text="hello",
        ok=True,
        exit_code=0,
        stdout="hello\n",
        stderr="",
    )
    assert store.updated == [
        {
            "run_id": "run-1",
            "status": RunStatus.RUNNING,
            "current": None,
            "context": context,
        }
    ]


def test_execute_shell_step_raises_on_non_zero_exit_when_check_is_true() -> None:
    process_runner = _FakeProcessRunner(
        output=ToolProcessOutput(
            exit_code=7,
            stdout="",
            stderr="boom\n",
        )
    )
    use_case = _build_use_case(process_runner=process_runner)
    context = RunContext(inputs={}, step_executions={})

    with pytest.raises(ValueError, match="Shell step 'run_tests' failed: boom"):
        use_case.execute(
            CurrentStep(
                run_id="run-1",
                step_index=0,
                step_id="run_tests",
                step_type=StepType.SHELL,
                step={"command": "exit 7"},
                context=context,
            )
        )

    assert context.step_executions == {}


def test_execute_shell_step_keeps_legacy_non_zero_error_when_stderr_is_empty() -> None:
    process_runner = _FakeProcessRunner(
        output=ToolProcessOutput(
            exit_code=7,
            stdout="",
            stderr="",
        )
    )
    use_case = _build_use_case(process_runner=process_runner)
    context = RunContext(inputs={}, step_executions={})

    with pytest.raises(ValueError, match="Shell step 'run_tests' failed: $"):
        use_case.execute(
            CurrentStep(
                run_id="run-1",
                step_index=0,
                step_id="run_tests",
                step_type=StepType.SHELL,
                step={"command": "exit 7"},
                context=context,
            )
        )

    assert context.step_executions == {}


def test_execute_shell_step_keeps_non_zero_exit_in_output_when_check_is_false() -> None:
    store = _FakeStore()
    process_runner = _FakeProcessRunner(
        output=ToolProcessOutput(
            exit_code=7,
            stdout="",
            stderr="boom\n",
        )
    )
    use_case = _build_use_case(store=store, process_runner=process_runner)
    context = RunContext(inputs={}, step_executions={})

    result = use_case.execute(
        CurrentStep(
            run_id="run-1",
            step_index=0,
            step_id="run_tests",
            step_type=StepType.SHELL,
            step={"command": "exit 7", "check": False},
            context=context,
        )
    )

    assert result.status == StepExecutionStatus.COMPLETED
    assert result.execution is not None
    assert result.execution.output == ShellOutput(
        text="boom",
        ok=False,
        exit_code=7,
        stdout="",
        stderr="boom\n",
    )


@pytest.mark.parametrize(
    ("start_result", "wait_result", "error"),
    [
        (ToolProcessStartFailed(error="process could not start"), None, "process could not start"),
        (
            None,
            ToolProcessWaitFailed(error="process could not complete"),
            "process could not complete",
        ),
    ],
)
@pytest.mark.parametrize("check", [False, True])
def test_execute_shell_step_handles_process_failure(
    start_result: ToolProcessStartResult | None,
    wait_result: ToolProcessWaitResult | None,
    error: str,
    check: bool,
) -> None:
    process_runner = _FakeProcessRunner(
        start_result=start_result,
        wait_result=wait_result,
    )
    use_case = _build_use_case(process_runner=process_runner)
    context = RunContext(inputs={}, step_executions={})
    current_step = CurrentStep(
        run_id="run-1",
        step_index=0,
        step_id="run_tests",
        step_type=StepType.SHELL,
        step={"command": "pwd", "check": check},
        context=context,
    )

    if check:
        with pytest.raises(ValueError, match=error):
            use_case.execute(current_step)
        assert context.step_executions == {}
        return

    result = use_case.execute(current_step)

    assert result.status == StepExecutionStatus.COMPLETED
    assert result.execution is not None
    assert result.execution.output == ShellOutput(
        text=error,
        ok=False,
        exit_code=1,
        stdout="",
        stderr=error,
    )


def test_execute_shell_step_raises_clear_timeout_error() -> None:
    process_runner = _FakeProcessRunner(wait_result=ToolProcessTimedOut())
    use_case = _build_use_case(process_runner=process_runner)

    with pytest.raises(ValueError, match="timed out after 3s"):
        use_case.execute(
            CurrentStep(
                run_id="run-1",
                step_index=0,
                step_id="run_tests",
                step_type=StepType.SHELL,
                step={"command": "sleep 10", "timeout": 3},
                context=RunContext(inputs={}, step_executions={}),
            )
        )


def test_execute_shell_step_raises_policy_error_before_process_starts() -> None:
    process_runner = _FakeProcessRunner()
    use_case = _build_use_case(process_runner=process_runner)

    with pytest.raises(ValueError, match="shell command path escapes allowed_paths"):
        use_case.execute(
            CurrentStep(
                run_id="run-1",
                step_index=0,
                step_id="run_tests",
                step_type=StepType.SHELL,
                step={"command": "cat /etc/passwd"},
                context=RunContext(inputs={}, step_executions={}),
            )
        )

    assert process_runner.requests == []


def test_execute_shell_step_pops_step_interrupt_while_waiting_for_process() -> None:
    agent_steering_store = _FakeAgentSteeringStore(interrupted=True)
    process_runner = _FakeProcessRunner()
    use_case = _build_use_case(
        process_runner=process_runner,
        agent_steering_store=agent_steering_store,
    )

    with pytest.raises(ValueError, match="was interrupted"):
        use_case.execute(
            CurrentStep(
                run_id="run-1",
                step_index=0,
                step_id="run_tests",
                step_type=StepType.SHELL,
                step={"command": "sleep 10"},
                context=RunContext(inputs={}, step_executions={}),
            )
        )

    assert process_runner.interrupt_signal_seen is True
    assert agent_steering_store.popped == [("run-1", SteeringStepInterrupt)]


def _build_run() -> object:
    from skiller.domain.run.run_model import Run

    return Run(
        id="run-1",
        flow_path=Path("moonshot.yaml"),
        snapshot={},
        status="RUNNING",
        current=None,
        context=RunContext(inputs={}, step_executions={}),
        created_at="",
        updated_at="",
    )


def test_execute_shell_step_preserves_local_variable_script() -> None:
    process_runner = _FakeProcessRunner()
    use_case = _build_use_case(process_runner=process_runner)
    command = 'settings_dir="$HOME/.skiller/settings"\nconfig_file="$settings_dir/providers.json"'
    current_step = CurrentStep(
        run_id="run-1",
        step_index=0,
        step_id="backup_provider_config",
        step_type=StepType.SHELL,
        step={"command": command},
        context=RunContext(inputs={}, step_executions={}),
    )

    result = use_case.execute(current_step)

    assert result.status == StepExecutionStatus.COMPLETED
    assert process_runner.requests[0].command[-1] == command


def test_execute_shell_step_defaults_allowed_paths_with_flow_dir(tmp_path: Path) -> None:
    flow_dir = tmp_path / "flows" / "auths"
    flow_dir.mkdir(parents=True)
    process_runner = _FakeProcessRunner()
    use_case = _build_use_case(
        process_runner=process_runner,
        flow_runner=_FakeFlowRunner(flow_dir),
    )

    script = flow_dir / "helper.py"
    script.write_text("print('ok')", encoding="utf-8")
    command = f"cat {script} && cd {flow_dir}"

    result = use_case.execute(
        CurrentStep(
            run_id="run-1",
            step_index=0,
            step_id="run_tests",
            step_type=StepType.SHELL,
            step={
                "command": command,
                "cwd": ".",
            },
            context=RunContext(inputs={}, step_executions={}),
        )
    )

    assert result.status == StepExecutionStatus.COMPLETED
    assert len(process_runner.requests) == 1
    assert process_runner.requests[0].command == ["/bin/bash", "-lc", command]


def test_execute_shell_step_resolves_relative_allowed_paths_from_flow_dir(
    tmp_path: Path,
) -> None:
    flow_dir = tmp_path / "flows" / "auths"
    flow_dir.mkdir(parents=True)
    use_case = _build_use_case(flow_runner=_FakeFlowRunner(flow_dir))
    current_step = CurrentStep(
        run_id="run-1",
        step_index=0,
        step_id="run_tests",
        step_type=StepType.SHELL,
        step={"command": "printf hello", "allowed_paths": [".", "./helpers"]},
        context=RunContext(inputs={}, step_executions={}),
    )

    config = use_case._step_shell_config(current_step)

    assert config.allowed_paths == (
        Path.cwd().resolve(),
        flow_dir.resolve(),
        Path(sys.executable).resolve(),
        flow_dir.resolve(),
        (flow_dir / "helpers").resolve(),
    )


def test_execute_shell_step_defaults_allow_python_executable(tmp_path: Path) -> None:
    import sys

    flow_dir = tmp_path / "flows"
    flow_dir.mkdir(parents=True)
    process_runner = _FakeProcessRunner()
    use_case = _build_use_case(
        process_runner=process_runner,
        flow_runner=_FakeFlowRunner(flow_dir),
    )

    python_bin = str(Path(sys.executable).resolve())
    command = f'"{python_bin}" --version'

    result = use_case.execute(
        CurrentStep(
            run_id="run-1",
            step_index=0,
            step_id="run_tests",
            step_type=StepType.SHELL,
            step={
                "command": command,
                "cwd": ".",
            },
            context=RunContext(inputs={}, step_executions={}),
        )
    )

    assert result.status == StepExecutionStatus.COMPLETED


def test_execute_shell_step_runs_env_prefixed_python_heredoc(tmp_path: Path) -> None:
    import sys

    from skiller.infrastructure.tools.process.default_tool_process import (
        DefaultToolProcessRunner,
    )

    flow_dir = tmp_path / "flows" / "auths"
    flow_dir.mkdir(parents=True)
    helper = flow_dir / "moonshot_auth.py"
    helper.write_text("print('auth-helper')", encoding="utf-8")
    out_dir = flow_dir / "out"
    out_dir.mkdir()

    python_bin = sys.executable
    command = f"""set -eu

helper_out="$({python_bin} "{flow_dir}/moonshot_auth.py")"

CONFIG_FILE="{out_dir}/config.json" SECRET_FILE="$helper_out" {python_bin} - <<'PY'
import json
import os
from pathlib import Path

config_file = Path(os.environ["CONFIG_FILE"])
config_file.write_text(
    json.dumps({{"secret": os.environ["SECRET_FILE"]}}) + "\\n",
    encoding="utf-8",
)
PY
"""

    use_case = ExecuteShellStepUseCase(
        store=_FakeStore(),
        shell_tool=ShellProcessTool(helper=ShellHelperTool(shell="/bin/bash")),
        process_runner=DefaultToolProcessRunner(),
        agent_steering_store=_FakeAgentSteeringStore(),
        flow_runner=_FakeFlowRunner(flow_dir),
    )

    result = use_case.execute(
        CurrentStep(
            run_id="run-1",
            step_index=0,
            step_id="write_moonshot_config",
            step_type=StepType.SHELL,
            step={
                "command": command,
                "cwd": ".",
            },
            context=RunContext(inputs={}, step_executions={}),
        )
    )

    assert result.status == StepExecutionStatus.COMPLETED
    config_text = (out_dir / "config.json").read_text(encoding="utf-8").strip()
    assert config_text == '{"secret": "auth-helper"}'


def test_execute_shell_step_passes_structured_env_value_as_json(tmp_path: Path) -> None:
    import sys

    from skiller.infrastructure.tools.process.default_tool_process import (
        DefaultToolProcessRunner,
    )

    flow_dir = tmp_path / "flows"
    flow_dir.mkdir()
    python_bin = sys.executable
    command = f'"{python_bin}" -c "import os; print(os.environ[\'EVENT\'])"'
    use_case = ExecuteShellStepUseCase(
        store=_FakeStore(),
        shell_tool=ShellProcessTool(helper=ShellHelperTool(shell="/bin/bash")),
        process_runner=DefaultToolProcessRunner(),
        agent_steering_store=_FakeAgentSteeringStore(),
        flow_runner=_FakeFlowRunner(flow_dir),
    )

    result = use_case.execute(
        CurrentStep(
            run_id="run-1",
            step_index=0,
            step_id="inspect_event",
            step_type=StepType.SHELL,
            step={
                "command": command,
                "cwd": ".",
                "env": {"EVENT": {"kind": "message", "id": 42}},
            },
            context=RunContext(inputs={}, step_executions={}),
        )
    )

    assert result.status == StepExecutionStatus.COMPLETED
    assert result.execution is not None
    assert result.execution.output.stdout == '{"kind":"message","id":42}\n'

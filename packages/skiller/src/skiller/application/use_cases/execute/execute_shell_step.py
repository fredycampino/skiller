from __future__ import annotations

import sys
from pathlib import Path

from skiller.application.tools.shell import ShellProcessTool
from skiller.application.tools.shell.config import ShellToolRuntimeConfig
from skiller.domain.run.run_model import RunStatus
from skiller.domain.run.run_store_port import RunStorePort
from skiller.domain.run.steering_model import SteeringStepInterrupt
from skiller.domain.shared.steering_port import SteeringPort
from skiller.domain.step.current_step_model import CurrentStep
from skiller.domain.step.runner_port import RunnerPort
from skiller.domain.step.step_execution_model import ShellOutput, StepExecution
from skiller.domain.step.step_execution_result_model import (
    StepAdvance,
    StepExecutionStatus,
)
from skiller.domain.tool.tool_contract import (
    ToolInput,
    ToolPolicyStatus,
    ToolResult,
    ToolResultStatus,
)
from skiller.domain.tool.tool_process_model import (
    ToolProcessCompleted,
    ToolProcessInterrupt,
    ToolProcessInterrupted,
    ToolProcessInterruptSignal,
    ToolProcessRequest,
    ToolProcessStartFailed,
    ToolProcessTimedOut,
    ToolProcessWait,
    ToolProcessWaitFailed,
)
from skiller.domain.tool.tool_process_port import ToolProcessPort


class ExecuteShellStepUseCase(ToolProcessInterruptSignal):
    def __init__(
        self,
        store: RunStorePort,
        shell_tool: ShellProcessTool,
        process_runner: ToolProcessPort,
        agent_steering_store: SteeringPort,
        flow_runner: RunnerPort,
    ) -> None:
        self.store = store
        self.shell_tool = shell_tool
        self.process_runner = process_runner
        self.agent_steering_store = agent_steering_store
        self.flow_runner = flow_runner

    def execute(self, current_step: CurrentStep) -> StepAdvance:
        step_id = current_step.step_id
        step = current_step.step
        shell_config = self._step_shell_config(current_step)

        check = self._parse_check(step_id=step_id, value=step.get("check"))
        shell_request_result = self.shell_tool.request(
            ToolInput(
                run_id=current_step.run_id,
                step_id=step_id,
                tool_call_id=step_id,
                args={
                    "command": step.get("command"),
                    "cwd": step.get("cwd"),
                    "env": step.get("env"),
                    "timeout": step.get("timeout"),
                },
            )
        )
        if not shell_request_result.ok:
            raise ValueError(shell_request_result.error or f"Shell step '{step_id}' request failed")
        if shell_request_result.request is None:
            raise ValueError(f"Shell step '{step_id}' request returned no request")
        shell_request = shell_request_result.request
        policy_result = self.shell_tool.policy(
            config=shell_config,
            request=shell_request,
        )
        if policy_result.status != ToolPolicyStatus.ALLOWED:
            raise ValueError(policy_result.error or f"Shell step '{step_id}' was blocked")
        if policy_result.request is None:
            raise ValueError(f"Shell step '{step_id}' policy returned no request")
        shell_request = policy_result.request

        try:
            process_request = self.shell_tool.call(
                config=shell_config,
                request=shell_request,
            )
        except (RuntimeError, ValueError) as exc:
            result = self._process_failure_result(error=str(exc))
        else:
            result = self._execute_shell_process(
                run_id=current_step.run_id,
                step_id=step_id,
                request=process_request,
            )

        result_data = result.data
        if check and bool(result_data.get("ok")) is False:
            stderr = str(result_data.get("stderr", "")).strip()
            raise ValueError(f"Shell step '{step_id}' failed: {stderr}")

        output_payload = self._build_output_payload(result)
        execution = StepExecution(
            step_type=current_step.step_type,
            input={
                "command": shell_request.command,
                "cwd": shell_request.cwd,
                "env": shell_request.env,
                "timeout": shell_request.timeout,
                "check": check,
            },
            evaluation={},
            output=ShellOutput(
                text=result.text or self._build_output_text(output_payload),
                ok=bool(output_payload.get("ok")),
                exit_code=int(output_payload.get("exit_code", 0)),
                stdout=str(output_payload.get("stdout", "")),
                stderr=str(output_payload.get("stderr", "")),
            ),
        )
        current_step.context.step_executions[step_id] = execution
        return self._advance(current_step=current_step, execution=execution)

    def _parse_check(self, *, step_id: str, value: object) -> bool:
        if value is None:
            return True
        if isinstance(value, bool):
            return value
        raise ValueError(f"Step '{step_id}' requires boolean check")

    def _step_shell_config(self, current_step: CurrentStep) -> ShellToolRuntimeConfig:
        run = self.store.get_run(current_step.run_id)
        flow_dir = self.flow_runner.resolve_flow_dir(run.flow_path).resolve()
        allowed_paths = [
            Path.cwd().resolve(),
            flow_dir,
            Path(sys.executable).resolve(),
        ]
        raw_allowed_paths = current_step.step.get("allowed_paths") or []
        if not isinstance(raw_allowed_paths, list):
            return ShellToolRuntimeConfig(
                definition=ShellProcessTool,
                allowed_paths=tuple(allowed_paths),
                expand_paths=False,
            )

        for raw_path in raw_allowed_paths:
            if not isinstance(raw_path, str) or not raw_path.strip():
                raise ValueError(
                    "Shell step field 'allowed_paths' must be a list of non-empty strings"
                )
            path = Path(raw_path).expanduser()
            if not path.is_absolute():
                path = flow_dir / path
            allowed_paths.append(path.resolve(strict=False))

        return ShellToolRuntimeConfig(
            definition=ShellProcessTool,
            allowed_paths=tuple(allowed_paths),
            expand_paths=False,
        )

    def _execute_shell_process(
        self,
        *,
        run_id: str,
        step_id: str,
        request: ToolProcessRequest,
    ) -> ToolResult:
        start_result = self.process_runner.popen(request)
        if isinstance(start_result, ToolProcessStartFailed):
            return self._process_failure_result(error=start_result.error)

        wait_result = self.process_runner.wait(
            ToolProcessWait(
                handle=start_result.handle,
                timeout=request.timeout,
                interrupt=ToolProcessInterrupt(
                    run_id=run_id,
                    signal=self,
                ),
            )
        )
        if isinstance(wait_result, ToolProcessWaitFailed):
            return self._process_failure_result(error=wait_result.error)
        if isinstance(wait_result, ToolProcessTimedOut):
            timeout = _format_timeout(request.timeout)
            raise ValueError(f"Shell step '{step_id}' timed out after {timeout}")
        if isinstance(wait_result, ToolProcessInterrupted):
            raise ValueError(f"Shell step '{step_id}' was interrupted")
        if isinstance(wait_result, ToolProcessCompleted):
            return self.shell_tool.result(wait_result.output)

        raise RuntimeError(f"Unsupported tool process wait result: {type(wait_result).__name__}")

    def _process_failure_result(self, *, error: str) -> ToolResult:
        return ToolResult(
            name=self.shell_tool.name,
            status=ToolResultStatus.FAILED,
            data={"ok": False, "exit_code": 1, "stdout": "", "stderr": error},
            text=error,
            error=error,
        )

    def is_interrupted(self, run_id: str) -> bool:
        return bool(self.agent_steering_store.pop(run_id, SteeringStepInterrupt))

    def _build_output_payload(self, result: ToolResult) -> dict[str, object]:
        return {
            "ok": bool(result.data.get("ok")),
            "exit_code": int(result.data.get("exit_code", 0)),
            "stdout": str(result.data.get("stdout", "")),
            "stderr": str(result.data.get("stderr", "")),
        }

    def _build_output_text(self, value: dict[str, object]) -> str:
        ok = bool(value.get("ok"))
        exit_code = int(value.get("exit_code", 0))
        stdout = str(value.get("stdout", "")).strip()
        stderr = str(value.get("stderr", "")).strip()

        if stdout:
            first_line = stdout.splitlines()[0].strip()
            if first_line:
                return first_line

        if ok:
            return "Command completed successfully."

        if stderr:
            first_line = stderr.splitlines()[0].strip()
            if first_line:
                return first_line

        return f"Command failed with exit code {exit_code}."

    def _advance(self, *, current_step: CurrentStep, execution: StepExecution) -> StepAdvance:
        step_id = current_step.step_id
        raw_next = current_step.step.get("next")

        if raw_next is None:
            self.store.update_run(
                current_step.run_id,
                status=RunStatus.RUNNING,
                context=current_step.context,
            )
            return StepAdvance(
                status=StepExecutionStatus.COMPLETED,
                execution=execution,
            )

        next_step_id = str(raw_next).strip()
        if not next_step_id:
            raise ValueError(f"Step '{step_id}' requires non-empty next")

        self.store.update_run(
            current_step.run_id,
            status=RunStatus.RUNNING,
            current=next_step_id,
            context=current_step.context,
        )
        return StepAdvance(
            status=StepExecutionStatus.NEXT,
            next_step_id=next_step_id,
            execution=execution,
        )


def _format_timeout(timeout: int | float | None) -> str:
    if isinstance(timeout, int):
        return f"{timeout}s"
    if isinstance(timeout, float):
        return f"{timeout:g}s"
    return "unknown timeout"

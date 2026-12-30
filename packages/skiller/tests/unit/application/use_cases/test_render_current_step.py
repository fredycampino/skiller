from pathlib import Path

import pytest

from skiller.application.use_cases.render.render_current_step import (
    RenderCurrentStepUseCase,
)
from skiller.domain.flow.flow_run_reference import FlowRunReference
from skiller.domain.run.run_context_model import RunContext
from skiller.domain.run.run_model import Run, RunStatus
from skiller.domain.step.current_step_model import CurrentStepStatus
from skiller.domain.step.step_type import StepType

pytestmark = pytest.mark.unit


class _FakeStore:
    def __init__(self, run: Run | None) -> None:
        self._run = run

    def get_run(self, run_id: str) -> Run | None:
        _ = run_id
        return self._run


class _FakeSkillRunner:
    def __init__(self, skill: object) -> None:
        self._skill = skill
        self.render_calls: list[dict[str, object]] = []
        self.load_calls: list[Path] = []
        self.read_skill_file_calls: list[tuple[Path, str]] = []

    def load(self, flow_path: Path):  # noqa: ANN202
        self.load_calls.append(flow_path)
        return self._skill

    def render(
        self,
        step: dict[str, object],
        context: dict[str, object],
        *,
        flow: FlowRunReference,
    ) -> dict[str, object]:
        self.render_calls.append(
            {
                "step": step,
                "context": context,
                "flow": flow,
            }
        )
        rendered = dict(step)
        rendered["rendered"] = True
        return rendered

    def read_instruction(self, flow_path: Path, reference: str) -> str:
        return self.read_file(flow_path, reference)

    def read_system_file(self, flow_path: Path, file_ref: str) -> str:
        return self.read_file(flow_path, file_ref)

    def read_file(self, flow_path: Path, file_ref: str) -> str:
        self.read_skill_file_calls.append((flow_path, file_ref))
        return "Resolved system prompt"


def _build_run(
    *,
    status: str = RunStatus.CREATED.value,
    current: str | None = "show_message",
    snapshot: object | None = None,
) -> Run:
    return Run(
        id="run-1",
        flow_path=Path("/flows/demo.yaml"),
        snapshot=snapshot
        if snapshot is not None
        else {"start": "show_message", "steps": [{"notify": "show_message"}]},
        status=status,
        current=current,
        context=RunContext(inputs={"repo": "acme"}, step_executions={}),
        created_at="2026-03-07 10:00:00",
        updated_at="2026-03-07 10:00:00",
    )


def test_returns_run_not_found_when_missing() -> None:
    use_case = RenderCurrentStepUseCase(
        store=_FakeStore(None),
        skill_runner=_FakeSkillRunner({"steps": []}),
    )

    result = use_case.execute("missing")

    assert result.status == CurrentStepStatus.RUN_NOT_FOUND
    assert result.current_step is None


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (RunStatus.CANCELLED.value, CurrentStepStatus.CANCELLED),
        (RunStatus.WAITING.value, CurrentStepStatus.WAITING),
    ],
)
def test_blocks_when_run_is_not_executable(status: str, expected: CurrentStepStatus) -> None:
    run = _build_run(status=status)
    use_case = RenderCurrentStepUseCase(
        store=_FakeStore(run),
        skill_runner=_FakeSkillRunner({"steps": []}),
    )

    result = use_case.execute("run-1")

    assert result.status == expected
    assert result.current_step is None


def test_returns_invalid_skill_when_current_is_missing() -> None:
    run = _build_run(current=None)
    use_case = RenderCurrentStepUseCase(
        store=_FakeStore(run), skill_runner=_FakeSkillRunner({"steps": []})
    )

    result = use_case.execute("run-1")

    assert result.status == CurrentStepStatus.INVALID_SKILL
    assert result.current_step is None


def test_returns_ready_with_rendered_step() -> None:
    run = _build_run(current="s2")
    run.snapshot = {
        "start": "s2",
        "steps": [{"notify": "show_message"}, {"mcp": "s2", "server": "local-mcp"}],
    }
    skill_runner = _FakeSkillRunner({"steps": [{"notify": "ignored"}]})
    use_case = RenderCurrentStepUseCase(store=_FakeStore(run), skill_runner=skill_runner)

    result = use_case.execute("run-1")

    assert result.status == CurrentStepStatus.READY
    assert result.current_step is not None
    assert result.current_step.step_index == 1
    assert result.current_step.step_id == "s2"
    assert result.current_step.step_type == StepType.MCP
    assert result.current_step.context == run.context
    assert result.current_step.step["rendered"] is True
    assert skill_runner.render_calls[0]["context"] == run.context.to_dict()
    assert skill_runner.render_calls[0]["flow"] is run
    assert skill_runner.load_calls == []


def test_resolves_agent_system_file() -> None:
    run = _build_run(current="support_agent")
    run.snapshot = {
        "start": "support_agent",
        "steps": [
            {
                "agent": "support_agent",
                "system": {"file": "./system.md"},
                "task": "Help user",
            }
        ],
    }
    skill_runner = _FakeSkillRunner({"steps": []})
    use_case = RenderCurrentStepUseCase(store=_FakeStore(run), skill_runner=skill_runner)

    result = use_case.execute("run-1")

    assert result.status == CurrentStepStatus.READY
    assert result.current_step is not None
    assert result.current_step.step["system"] == "Resolved system prompt"
    assert skill_runner.read_skill_file_calls == [(Path("/flows/demo.yaml"), "./system.md")]


def test_resolves_agent_local_instructions() -> None:
    run = _build_run(current="support_agent")
    run.snapshot = {
        "start": "support_agent",
        "steps": [
            {
                "agent": "support_agent",
                "system": "Be useful.",
                "instructions": ["./base.md", "../shared/rules.md"],
                "task": "Help user",
            }
        ],
    }
    skill_runner = _FakeSkillRunner({"steps": []})
    use_case = RenderCurrentStepUseCase(store=_FakeStore(run), skill_runner=skill_runner)

    result = use_case.execute("run-1")

    assert result.status == CurrentStepStatus.READY
    assert result.current_step is not None
    assert result.current_step.step["instructions"] == [
        "Resolved system prompt",
        "Resolved system prompt",
    ]
    assert skill_runner.read_skill_file_calls == [
        (Path("/flows/demo.yaml"), "./base.md"),
        (Path("/flows/demo.yaml"), "../shared/rules.md"),
    ]


@pytest.mark.parametrize("instructions", [None, "use-iterative-tasks", [""], [1], ["{{env.PATH}}"]])
def test_rejects_invalid_agent_instructions(instructions: object) -> None:
    run = _build_run(current="support_agent")
    run.snapshot = {
        "start": "support_agent",
        "steps": [
            {
                "agent": "support_agent",
                "system": "Be useful.",
                "instructions": instructions,
                "task": "Help user",
            }
        ],
    }
    use_case = RenderCurrentStepUseCase(
        store=_FakeStore(run), skill_runner=_FakeSkillRunner({"steps": []})
    )

    with pytest.raises(ValueError, match="instructions|templates"):
        use_case.execute("run-1")


def test_returns_ready_with_assign_step_type() -> None:
    run = _build_run(current="prepare")
    run.snapshot = {
        "start": "prepare",
        "steps": [{"assign": "prepare", "values": {"action": "retry"}}],
    }
    use_case = RenderCurrentStepUseCase(
        store=_FakeStore(run), skill_runner=_FakeSkillRunner({"steps": []})
    )

    result = use_case.execute("run-1")

    assert result.status == CurrentStepStatus.READY
    assert result.current_step is not None
    assert result.current_step.step_type == StepType.ASSIGN


def test_returns_ready_with_switch_step_type() -> None:
    run = _build_run(current="decide")
    run.snapshot = {
        "start": "decide",
        "steps": [
            {
                "switch": "decide",
                "value": '{{output_value("prepare_action").assigned.action}}',
                "cases": {"retry": "retry_notice"},
                "default": "unknown_action",
            }
        ],
    }
    use_case = RenderCurrentStepUseCase(
        store=_FakeStore(run), skill_runner=_FakeSkillRunner({"steps": []})
    )

    result = use_case.execute("run-1")

    assert result.status == CurrentStepStatus.READY
    assert result.current_step is not None
    assert result.current_step.step_type == StepType.SWITCH


def test_returns_ready_with_when_step_type() -> None:
    run = _build_run(current="decide")
    run.snapshot = {
        "start": "decide",
        "steps": [
            {
                "when": "decide",
                "value": '{{output_value("score")}}',
                "branches": [{"gt": 90, "then": "excellent"}],
                "default": "fail",
            }
        ],
    }
    use_case = RenderCurrentStepUseCase(
        store=_FakeStore(run), skill_runner=_FakeSkillRunner({"steps": []})
    )

    result = use_case.execute("run-1")

    assert result.status == CurrentStepStatus.READY
    assert result.current_step is not None
    assert result.current_step.step_type == StepType.WHEN


def test_returns_invalid_skill_when_skill_shape_is_wrong() -> None:
    run = _build_run(snapshot=[])  # type: ignore[arg-type]
    use_case = RenderCurrentStepUseCase(
        store=_FakeStore(run),
        skill_runner=_FakeSkillRunner(["not-a-dict"]),
    )

    result = use_case.execute("run-1")

    assert result.status == CurrentStepStatus.INVALID_SKILL
    assert result.current_step is None


def test_returns_invalid_skill_when_current_id_does_not_exist() -> None:
    run = _build_run(current="missing")
    run.snapshot = {"start": "show_message", "steps": [{"notify": "show_message"}]}
    use_case = RenderCurrentStepUseCase(
        store=_FakeStore(run), skill_runner=_FakeSkillRunner({"steps": []})
    )

    result = use_case.execute("run-1")

    assert result.status == CurrentStepStatus.INVALID_SKILL
    assert result.current_step is None


def test_agent_config_reference_bypasses_generic_template_rendering() -> None:
    reference = {"file": "${PROFILE_DIR}/reviewer.json"}
    run = _build_run(
        current="reviewer",
        snapshot={
            "steps": [
                {"agent": "reviewer", "system": "Review", "task": "Review", "config": reference}
            ]
        },
    )
    runner = _FakeSkillRunner({})
    result = RenderCurrentStepUseCase(store=_FakeStore(run), skill_runner=runner).execute("run-1")
    assert result.current_step is not None
    assert result.current_step.step["config"] == reference
    assert "config" not in runner.render_calls[0]["step"]


def test_system_file_reference_is_not_generic_template_rendered() -> None:
    reference = {"file": "${PROMPT_DIR}/prompt.md"}
    run = _build_run(
        current="reviewer",
        snapshot={"steps": [{"agent": "reviewer", "system": reference, "task": "Review"}]},
    )
    runner = _FakeSkillRunner({})
    result = RenderCurrentStepUseCase(store=_FakeStore(run), skill_runner=runner).execute("run-1")
    assert result.current_step.step["system"] == "Resolved system prompt"
    assert "system" not in runner.render_calls[0]["step"]
    assert runner.read_skill_file_calls == [(run.flow_path, "${PROMPT_DIR}/prompt.md")]


def test_instruction_references_bypass_templates_and_preserve_order() -> None:
    references = ["use-response-style", "${RULES_DIR}/rules.md", "../rules.md"]
    run = _build_run(
        current="reviewer",
        snapshot={
            "steps": [
                {
                    "agent": "reviewer",
                    "system": "Review",
                    "task": "Review",
                    "instructions": references,
                }
            ]
        },
    )
    runner = _FakeSkillRunner({})
    result = RenderCurrentStepUseCase(store=_FakeStore(run), skill_runner=runner).execute("run-1")
    assert "instructions" not in runner.render_calls[0]["step"]
    assert runner.read_skill_file_calls == [(run.flow_path, reference) for reference in references]
    assert result.current_step.step["instructions"] == ["Resolved system prompt"] * 3


@pytest.mark.parametrize(
    ("field", "failure"),
    [
        ("instructions", "missing"),
        ("system.file", "missing"),
        ("instructions", "directory"),
        ("instructions", "encoding"),
        ("instructions", "permission"),
    ],
)
def test_prompt_file_errors_are_recoverable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field: str, failure: str
) -> None:
    from skiller.domain.agent.config.validation import AgentConfigValidationErrorCode
    from skiller.infrastructure.skills.filesystem_runner_port import FilesystemRunnerPort

    prompt = tmp_path / "prompt.md"
    if failure == "directory":
        prompt.mkdir()
    if failure == "encoding":
        prompt.write_bytes(b"\xff")
    if failure == "permission":
        prompt.write_text("Instructions")

    original_read = Path.read_text

    def read_text(path: Path, *args, **kwargs):  # noqa: ANN002, ANN003, ANN202
        if path == prompt and failure == "permission":
            raise PermissionError(13, "Permission denied", str(path))
        return original_read(path, *args, **kwargs)

    if failure == "permission":
        monkeypatch.setattr(Path, "read_text", read_text)
    step = {"agent": "support_agent", "system": "Be useful", "task": "Pending message"}
    if field == "instructions":
        step["instructions"] = ["./prompt.md"]
    else:
        step["system"] = {"file": "./prompt.md"}
    run = _build_run(current="support_agent", snapshot={"steps": [step]})
    run.flow_path = tmp_path / "flow.yaml"
    use_case = RenderCurrentStepUseCase(
        store=_FakeStore(run), skill_runner=FilesystemRunnerPort()
    )

    result = use_case.execute(run.id)

    assert result.status == CurrentStepStatus.READY
    assert result.current_step is not None
    validation = result.current_step.agent_config_validation
    assert validation is not None
    assert validation.error == AgentConfigValidationErrorCode.PROMPT_FILE_UNREADABLE
    assert field in validation.message
    assert "./prompt.md" in validation.message
    assert str(prompt) in validation.message
    assert result.current_step.step["task"] == "Pending message"

    if failure != "missing":
        return

    prompt.write_text("Corrected instructions")
    recovered = use_case.execute(run.id)
    assert recovered.current_step is not None
    assert recovered.current_step.agent_config_validation is None
    if field == "instructions":
        assert recovered.current_step.step["instructions"] == ["Corrected instructions"]
    else:
        assert recovered.current_step.step["system"] == "Corrected instructions"


@pytest.mark.parametrize("value", [None, ""])
def test_missing_instruction_variable_is_recoverable(tmp_path, monkeypatch, value):
    from skiller.domain.agent.config.validation import AgentConfigValidationErrorCode
    from skiller.infrastructure.skills.filesystem_runner_port import FilesystemRunnerPort

    monkeypatch.delenv("TEST_RULES_FILE", raising=False)
    if value is not None:
        monkeypatch.setenv("TEST_RULES_FILE", value)
    step = {
        "agent": "support_agent", "system": "Be useful", "task": "Pending",
        "instructions": ["${TEST_RULES_FILE}"],
    }
    run = _build_run(current="support_agent", snapshot={"steps": [step]})
    run.flow_path = tmp_path / "flow.yaml"
    use_case = RenderCurrentStepUseCase(_FakeStore(run), FilesystemRunnerPort())
    result = use_case.execute(run.id)
    assert result.status == CurrentStepStatus.READY
    validation = result.current_step.agent_config_validation
    assert validation.error == AgentConfigValidationErrorCode.PROMPT_FILE_UNREADABLE
    assert "TEST_RULES_FILE" in validation.message
    prompt = tmp_path / "rules.md"
    prompt.write_text("Recovered")
    monkeypatch.setenv("TEST_RULES_FILE", str(prompt))
    recovered = use_case.execute(run.id)
    assert recovered.current_step.agent_config_validation is None
    assert recovered.current_step.step["instructions"] == ["Recovered"]

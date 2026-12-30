from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from skiller.domain.agent.config.prompt_file_error import AgentPromptFileError
from skiller.infrastructure.skills.filesystem_runner_port import FilesystemRunnerPort

pytestmark = pytest.mark.unit


@dataclass(frozen=True)
class _FlowReference:
    id: str
    flow_path: Path


def _build_render_runner(tmp_path) -> tuple[FilesystemRunnerPort, _FlowReference]:  # noqa: ANN001
    agents_dir = tmp_path / "agents"
    agent_dir = agents_dir / "demo"
    agent_dir.mkdir(parents=True)
    (agent_dir / "agent.yaml").write_text(
        "name: demo\nstart: check\nsteps: []\n",
        encoding="utf-8",
    )
    return FilesystemRunnerPort(), _FlowReference(
        id="run-demo",
        flow_path=agent_dir / "agent.yaml",
    )


def test_load_flow_from_yaml(tmp_path) -> None:  # noqa: ANN001
    flows_dir = tmp_path / "skills"
    flows_dir.mkdir()
    (flows_dir / "demo.yaml").write_text(
        "name: demo\nstart: demo_start\nsteps: []\n", encoding="utf-8"
    )

    runner = FilesystemRunnerPort()

    skill = runner.load(flows_dir / "demo.yaml")

    assert skill["name"] == "demo"
    assert skill["steps"] == []


def test_load_flow_from_explicit_yaml_path(tmp_path) -> None:  # noqa: ANN001
    skill_file = tmp_path / "external.yaml"
    skill_file.write_text("name: external\nstart: external_start\nsteps: []\n", encoding="utf-8")

    runner = FilesystemRunnerPort()

    skill = runner.load(skill_file)

    assert skill["name"] == "external"
    assert skill["steps"] == []


def test_load_flow_rejects_json(tmp_path) -> None:  # noqa: ANN001
    skill_file = tmp_path / "external.json"
    skill_file.write_text("{}", encoding="utf-8")

    runner = FilesystemRunnerPort()

    with pytest.raises(ValueError, match="Unsupported flow file extension"):
        runner.load(skill_file)


def test_read_file_from_internal_agent_directory(tmp_path) -> None:  # noqa: ANN001
    agents_dir = tmp_path / "agents"
    agent_dir = agents_dir / "demo"
    agent_dir.mkdir(parents=True)
    (agent_dir / "agent.yaml").write_text(
        "name: demo\nstart: support_agent\nsteps: []\n",
        encoding="utf-8",
    )
    (agent_dir / "system.md").write_text("System prompt\n", encoding="utf-8")
    runner = FilesystemRunnerPort()

    content = runner.read_file(agent_dir / "agent.yaml", "./system.md")

    assert content == "System prompt\n"


def test_resolve_file_path_from_internal_agent_directory(tmp_path) -> None:  # noqa: ANN001
    agents_dir = tmp_path / "agents"
    agent_dir = agents_dir / "demo"
    agent_dir.mkdir(parents=True)
    (agent_dir / "agent.yaml").write_text(
        "name: demo\nstart: support_agent\nsteps: []\n",
        encoding="utf-8",
    )
    runner = FilesystemRunnerPort()

    path = runner.resolve_file_path(agent_dir / "agent.yaml", "agent.json")

    assert path == agent_dir / "agent.json"


def test_read_file_rejects_escape_from_flow_directory(tmp_path) -> None:  # noqa: ANN001
    agents_dir = tmp_path / "agents"
    agent_dir = agents_dir / "demo"
    agent_dir.mkdir(parents=True)
    (agent_dir / "agent.yaml").write_text(
        "name: demo\nstart: support_agent\nsteps: []\n",
        encoding="utf-8",
    )
    (agents_dir / "secret.md").write_text("secret", encoding="utf-8")
    runner = FilesystemRunnerPort()

    with pytest.raises(ValueError, match="escapes flow directory"):
        runner.read_file(agent_dir / "agent.yaml", "../secret.md")


def test_read_file_from_file_source_directory(tmp_path) -> None:  # noqa: ANN001
    skill_file = tmp_path / "external.yaml"
    skill_file.write_text(
        "name: external\nstart: support_agent\nsteps: []\n",
        encoding="utf-8",
    )
    (tmp_path / "system.md").write_text("External system\n", encoding="utf-8")
    runner = FilesystemRunnerPort()

    content = runner.read_file(skill_file, "system.md")

    assert content == "External system\n"


def test_load_rejects_invalid_extension() -> None:
    runner = FilesystemRunnerPort()

    with pytest.raises(ValueError, match="Unsupported flow file extension"):
        runner.load(Path("/tmp/demo.txt"))


def test_render_step_preserves_type_for_full_template_value(tmp_path) -> None:  # noqa: ANN001
    runner, flow = _build_render_runner(tmp_path)

    rendered = runner.render(
        {
            "values": {
                "copied_object": '{{output_value("analysis").data}}',
                "copied_list": '{{output_value("analysis").data.tags}}',
                "text": 'severity={{output_value("analysis").data.severity}}',
            },
        },
        {
            "step_executions": {
                "analysis": {
                    "step_type": "agent",
                    "input": {},
                    "evaluation": {},
                    "output": {
                        "text": "ok",
                        "value": {
                            "data": {
                                "severity": "low",
                                "tags": ["triage", "retry"],
                            }
                        },
                        "body_ref": None,
                    },
                }
            }
        },
        flow=flow,
    )

    assert rendered["values"]["copied_object"] == {
        "severity": "low",
        "tags": ["triage", "retry"],
    }
    assert rendered["values"]["copied_list"] == ["triage", "retry"]
    assert rendered["values"]["text"] == "severity=low"


def test_render_step_resolves_optional_final_output_value_field(tmp_path) -> None:  # noqa: ANN001
    runner, flow = _build_render_runner(tmp_path)
    context = {
        "step_executions": {
            "wait_event": {
                "step_type": "wait_webhook",
                "input": {},
                "evaluation": {},
                "output": {
                    "text": "Event received.",
                    "value": {
                        "payload": {
                            "message": {
                                "text": "Hello",
                            }
                        }
                    },
                    "body_ref": None,
                },
            }
        }
    }

    existing = runner.render(
        {"value": '{{output_value("wait_event").payload.message.text?}}'},
        context,
        flow=flow,
    )
    missing = runner.render(
        {"value": '{{output_value("wait_event").payload.message.image?}}'},
        context,
        flow=flow,
    )
    interpolated = runner.render(
        {"message": 'text={{output_value("wait_event").payload.message.image?}}'},
        context,
        flow=flow,
    )

    assert existing == {"value": "Hello"}
    assert missing == {"value": None}
    assert interpolated == {"message": "text="}


def test_render_step_keeps_strict_null_output_value_in_interpolated_text(tmp_path) -> None:  # noqa: ANN001
    runner, flow = _build_render_runner(tmp_path)

    rendered = runner.render(
        {"message": 'value={{output_value("step").field}}'},
        {
            "step_executions": {
                "step": {
                    "step_type": "assign",
                    "input": {},
                    "evaluation": {},
                    "output": {
                        "text": "Value assigned.",
                        "value": {"field": None},
                        "body_ref": None,
                    },
                }
            }
        },
        flow=flow,
    )

    assert rendered == {"message": "value=None"}


def test_render_step_keeps_intermediate_optional_output_value_path_strict(tmp_path) -> None:  # noqa: ANN001
    runner, flow = _build_render_runner(tmp_path)

    with pytest.raises(ValueError, match="OUTPUT_VALUE_PATH_MISSING"):
        runner.render(
            {"value": '{{output_value("wait_event").payload.unknown.text?}}'},
            {
                "step_executions": {
                    "wait_event": {
                        "step_type": "wait_webhook",
                        "input": {},
                        "evaluation": {},
                        "output": {
                            "text": "Event received.",
                            "value": {"payload": {}},
                            "body_ref": None,
                        },
                    }
                }
            },
            flow=flow,
        )


def test_render_step_can_resolve_env_values(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:  # noqa: ANN001
    monkeypatch.setenv("AGENT_GITHUB_MCP_URL", "https://api.github.example/mcp")
    monkeypatch.setenv("AGENT_GITHUB_MCP_TOKEN", "secret-token")
    runner, flow = _build_render_runner(tmp_path)

    rendered = runner.render(
        {
            "mcp": [
                {
                    "name": "github",
                    "transport": "streamable-http",
                    "url": "{{env.AGENT_GITHUB_MCP_URL}}",
                    "headers": {
                        "Authorization": "Bearer {{env.AGENT_GITHUB_MCP_TOKEN}}",
                    },
                }
            ]
        },
        {"inputs": {}, "step_executions": {}},
        flow=flow,
    )

    assert rendered["mcp"][0]["url"] == "https://api.github.example/mcp"
    assert rendered["mcp"][0]["headers"]["Authorization"] == "Bearer secret-token"


def test_render_step_can_resolve_internal_flow_directory(tmp_path) -> None:  # noqa: ANN001
    agents_dir = tmp_path / "agents"
    agent_dir = agents_dir / "auths" / "openai"
    agent_dir.mkdir(parents=True)
    (agent_dir / "agent.yaml").write_text(
        "name: auths/openai\nstart: check_provider_config\nsteps: []\n",
        encoding="utf-8",
    )
    runner = FilesystemRunnerPort()

    rendered = runner.render(
        {
            "command": 'python3 "{{flow.dir}}/openai_auth.py" api-key-file minimax',
        },
        {"inputs": {}, "step_executions": {}},
        flow=_FlowReference(
            id="run-openai",
            flow_path=agent_dir / "agent.yaml",
        ),
    )

    assert rendered["command"] == f'python3 "{agent_dir}/openai_auth.py" api-key-file minimax'


def test_render_step_can_resolve_flow_run_id(tmp_path) -> None:  # noqa: ANN001
    runner, flow = _build_render_runner(tmp_path)

    rendered = runner.render(
        {
            "run_id": "{{flow.run_id}}",
            "command": "echo {{flow.run_id}}",
        },
        {"inputs": {}, "step_executions": {}},
        flow=flow,
    )

    assert rendered == {
        "run_id": "run-demo",
        "command": "echo run-demo",
    }


def test_render_step_can_resolve_runtime_python(tmp_path) -> None:  # noqa: ANN001
    runner, flow = _build_render_runner(tmp_path)

    rendered = runner.render(
        {
            "python": "{{runtime.python}}",
            "command": '"{{runtime.python}}" "{{flow.dir}}/helper.py"',
        },
        {"inputs": {}, "runtime": {"python": "untrusted-python"}, "step_executions": {}},
        flow=flow,
    )

    assert rendered == {
        "python": sys.executable,
        "command": f'"{sys.executable}" "{tmp_path}/agents/demo/helper.py"',
    }


def test_render_step_can_resolve_runtime_venv(tmp_path) -> None:  # noqa: ANN001
    runner, flow = _build_render_runner(tmp_path)

    rendered = runner.render(
        {"allowed_paths": ["{{runtime.venv}}"]},
        {"inputs": {}, "step_executions": {}},
        flow=flow,
    )

    assert rendered == {"allowed_paths": [str(Path(sys.prefix).resolve())]}


def test_render_step_can_resolve_file_flow_directory(tmp_path) -> None:  # noqa: ANN001
    flow_file = tmp_path / "external.yaml"
    flow_file.write_text(
        "name: external\nstart: check\nsteps: []\n",
        encoding="utf-8",
    )
    runner = FilesystemRunnerPort()

    rendered = runner.render(
        {
            "command": 'python3 "{{flow.dir}}/helper.py" check',
        },
        {"inputs": {}, "step_executions": {}},
        flow=_FlowReference(
            id="run-external",
            flow_path=flow_file,
        ),
    )

    assert rendered["command"] == f'python3 "{tmp_path}/helper.py" check'


def test_file_flow_directory_remains_resolvable_after_flow_is_removed(tmp_path) -> None:  # noqa: ANN001
    flow_file = tmp_path / "external.yaml"
    flow_file.write_text("name: external\n", encoding="utf-8")
    runner = FilesystemRunnerPort()
    flow = _FlowReference(id="run-external", flow_path=flow_file)
    flow_file.unlink()

    assert runner.resolve_flow_dir(flow.flow_path) == tmp_path
    assert runner.render(
        {"directory": "{{flow.dir}}"},
        {"inputs": {}, "step_executions": {}},
        flow=flow,
    ) == {"directory": str(tmp_path)}


def test_render_step_can_resolve_output_value_from_persisted_output(tmp_path) -> None:  # noqa: ANN001
    runner, flow = _build_render_runner(tmp_path)

    rendered = runner.render(
        {
            "message": 'existing_output={{output_value("inspect_shell").stderr}}',
            "stderr": '{{output_value("inspect_shell").stderr}}',
        },
        {
            "step_executions": {
                "inspect_shell": {
                    "step_type": "shell",
                    "input": {},
                    "evaluation": {},
                    "output": {
                        "text": "ready",
                        "value": {
                            "ok": True,
                            "exit_code": 0,
                            "stdout": "",
                            "stderr": "line-a\nline-b",
                        },
                        "body_ref": None,
                    },
                }
            }
        },
        flow=flow,
    )

    assert rendered["message"] == "existing_output=line-a\nline-b"
    assert rendered["stderr"] == "line-a\nline-b"


def test_render_step_raises_clear_error_when_strict_output_value_path_is_missing(
    tmp_path,
) -> None:  # noqa: ANN001
    runner, flow = _build_render_runner(tmp_path)

    with pytest.raises(ValueError, match="OUTPUT_VALUE_PATH_MISSING"):
        runner.render(
            {
                "message": '{{output_value("inspect_shell").missing_field}}',
            },
            {
                "step_executions": {
                    "inspect_shell": {
                        "step_type": "shell",
                        "input": {},
                        "evaluation": {},
                        "output": {
                            "text": "ready",
                            "value": {"stderr": "ok"},
                            "body_ref": None,
                        },
                    }
                }
            },
            flow=flow,
        )


def test_render_step_rejects_direct_output_value_access(tmp_path) -> None:  # noqa: ANN001
    runner, flow = _build_render_runner(tmp_path)

    with pytest.raises(ValueError, match="FLOW_OUTPUT_VALUE_DIRECT_OUTPUT_ACCESS"):
        runner.render(
            {
                "message": "{{step_executions.inspect_shell.output.value.stderr}}",
            },
            {
                "step_executions": {
                    "inspect_shell": {
                        "step_type": "shell",
                        "input": {},
                        "evaluation": {},
                        "output": {
                            "text": "ready",
                            "value": {"stderr": "ok"},
                            "body_ref": None,
                        },
                    }
                }
            },
            flow=flow,
        )


@pytest.mark.parametrize("reference_kind", ["absolute", "relative", "environment", "home"])
def test_system_file_allows_external_prompt(tmp_path, monkeypatch, reference_kind) -> None:
    flow_dir = tmp_path / "flows"
    flow_dir.mkdir()
    prompt = tmp_path / "prompt.md"
    prompt.write_text("External {{inputs.task}} prompt", encoding="utf-8")
    monkeypatch.setenv("PROMPT_DIR", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    reference = {
        "absolute": str(prompt),
        "relative": "../prompt.md",
        "environment": "${PROMPT_DIR}/prompt.md",
        "home": "~/prompt.md",
    }[reference_kind]
    assert FilesystemRunnerPort().read_system_file(flow_dir / "agent.yaml", reference) == (
        "External {{inputs.task}} prompt"
    )


def test_system_file_missing_variable_fails(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("ABSENT_PROMPT", raising=False)
    with pytest.raises(ValueError, match="Missing or empty environment variable"):
        FilesystemRunnerPort().read_system_file(tmp_path / "agent.yaml", "$ABSENT_PROMPT")


def test_packaged_instruction_candidates_include_wheel_layout() -> None:
    from skiller.infrastructure.skills.filesystem_runner_port import (
        _packaged_instruction_dir_candidates,
    )

    module = Path(
        "/venv/lib/python3.11/site-packages/skiller/infrastructure/skills/filesystem_runner_port.py"
    )
    assert Path("/venv/lib/python3.11/site-packages/apps/instructions") in (
        _packaged_instruction_dir_candidates(module)
    )


def test_read_packaged_instructions() -> None:
    runner = FilesystemRunnerPort()
    assert runner.read_instruction(Path("/flows/a.yaml"), "use-response-style").startswith(
        "---\nname: use-response-style\n"
    )


@pytest.mark.parametrize(
    "reference",
    [
        "./rules.md",
        "rules.md",
        "../rules.md",
        "${INSTRUCTIONS_DIR}/${PROFILE_NAME}.md",
        "$INSTRUCTION_FILE",
    ],
)
def test_read_instruction_paths(tmp_path, monkeypatch, reference) -> None:
    flow_dir = tmp_path / "flows"
    flow_dir.mkdir()
    for directory in (tmp_path, flow_dir):
        (directory / "rules.md").write_text("Rules {{inputs.task}}", encoding="utf-8")
    monkeypatch.setenv("INSTRUCTIONS_DIR", str(tmp_path))
    monkeypatch.setenv("PROFILE_NAME", "rules")
    monkeypatch.setenv("INSTRUCTION_FILE", str(tmp_path / "rules.md"))
    assert FilesystemRunnerPort().read_instruction(flow_dir / "a.yaml", reference) == (
        "Rules {{inputs.task}}"
    )


def test_env_result_slug_remains_a_file_reference(tmp_path, monkeypatch) -> None:
    (tmp_path / "use-response-style").write_text("Local rules", encoding="utf-8")
    monkeypatch.setenv("INSTRUCTION_FILE", "use-response-style")
    assert FilesystemRunnerPort().read_instruction(tmp_path / "a.yaml", "$INSTRUCTION_FILE") == (
        "Local rules"
    )


def test_missing_packaged_instruction_does_not_fall_back_to_local_file(tmp_path) -> None:
    (tmp_path / "not-a-packaged-instruction").write_text("Local", encoding="utf-8")
    with pytest.raises(AgentPromptFileError):
        FilesystemRunnerPort().read_instruction(tmp_path / "a.yaml", "not-a-packaged-instruction")


def test_instruction_search_prefers_directory_and_sorts_markdown(tmp_path):
    root = tmp_path / "instructions"
    directory = root / "review"
    directory.mkdir(parents=True)
    (directory / "z.md").write_text("Z", encoding="utf-8")
    (directory / "a.md").write_text("A", encoding="utf-8")
    (directory / "ignored.txt").write_text("ignored", encoding="utf-8")
    (root / "review.md").write_text("file", encoding="utf-8")
    runner = FilesystemRunnerPort(instruction_paths=lambda: (root,))
    assert runner.read_instruction(tmp_path / "flow.yaml", "review/") == "A\n\nZ"


def test_instruction_search_respects_root_order(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    (second / "review").mkdir(parents=True)
    (first / "review.md").write_text("first", encoding="utf-8")
    (second / "review" / "SKILL.md").write_text("second", encoding="utf-8")
    runner = FilesystemRunnerPort(instruction_paths=lambda: (first, second))
    assert runner.read_instruction(tmp_path / "flow.yaml", "review") == "first"


def test_empty_instruction_directory_does_not_fall_back(tmp_path):
    (tmp_path / "review").mkdir()
    (tmp_path / "review.md").write_text("file", encoding="utf-8")
    runner = FilesystemRunnerPort(instruction_paths=lambda: (tmp_path,))
    with pytest.raises(AgentPromptFileError, match="No Markdown files"):
        runner.read_instruction(tmp_path / "flow.yaml", "review/")


@pytest.mark.parametrize("reference", ["review", "review/"])
def test_instruction_types_do_not_fall_back(tmp_path, reference):
    if reference.endswith("/"):
        (tmp_path / "review.md").write_text("File")
    else:
        (tmp_path / "review").mkdir()
        (tmp_path / "review" / "rules.md").write_text("Directory")
    runner = FilesystemRunnerPort(instruction_paths=lambda: (tmp_path,))
    with pytest.raises(AgentPromptFileError, match="not found"):
        runner.read_instruction(tmp_path / "flow.yaml", reference)

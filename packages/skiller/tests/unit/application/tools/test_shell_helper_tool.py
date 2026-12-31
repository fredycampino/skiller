from unittest.mock import patch

import pytest

from skiller.application.tools.shell.helper_tool import ShellHelperTool
from skiller.application.tools.shell.models import ShellToolRequest
from skiller.domain.tool.tool_contract import ToolInput, ToolResultStatus
from skiller.domain.tool.tool_process_model import ToolProcessOutput, ToolProcessRequest

pytestmark = pytest.mark.unit


def test_schema_uses_caller_descriptions() -> None:
    schema = ShellHelperTool().schema(command_description="Run", cwd_description="Directory")
    properties = schema.value["properties"]
    assert properties["command"]["description"] == "Run"
    assert properties["cwd"]["description"] == "Directory"
    assert set(properties) == {"command", "cwd", "env", "timeout"}
    assert schema.value["required"] == ["command"]
    assert schema.value["additionalProperties"] is False


def test_request_preserves_strings_and_encodes_json_environment() -> None:
    args = {
        "command": "pwd",
        "cwd": " src ",
        "timeout": 4,
        "env": {"TEXT": " x ", "DATA": [True, None, {"á": 2}]},
    }
    result = ShellHelperTool().request(ToolInput("run", "step", "call", args))
    assert result.ok
    assert result.request == ShellToolRequest(
        command="pwd", cwd="src", timeout=4, env={"TEXT": " x ", "DATA": '[true,null,{"á":2}]'}
    )


@pytest.mark.parametrize(
    "args",
    [
        {},
        {"command": " "},
        {"command": "pwd", "env": []},
        {"command": "pwd", "env": {" ": 1}},
        {"command": "pwd", "env": {"X": float("nan")}},
    ],
)
def test_invalid_request_identifies_call(args: dict[str, object]) -> None:
    result = ShellHelperTool().request(ToolInput("run", "step", "id-42", args))
    assert not result.ok and result.request is None
    assert result.error and "id-42" in result.error


@pytest.mark.parametrize(("effective", "expected"), [(None, "src"), ("/work/src", "/work/src")])
def test_call_builds_process_without_starting_it(effective: str | None, expected: str) -> None:
    request = ShellToolRequest(
        command="pwd", cwd="src", effective_cwd=effective, env={"A": "1"}, timeout=5
    )
    process = ShellHelperTool(shell="/custom").call(request)
    assert process == ToolProcessRequest(
        command=["/custom", "-lc", "pwd"], cwd=expected, env={"A": "1"}, timeout=5
    )
    assert process.env is not request.env


@pytest.mark.parametrize("available", ["/custom", "/bin/bash", "/bin/sh", None])
def test_shell_resolution(available: str | None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHELL", "/custom")
    with (
        patch("pathlib.Path.is_file", return_value=True),
        patch("os.access", side_effect=lambda path, mode: str(path) == available),
    ):
        helper = ShellHelperTool()
        request = ShellToolRequest(command="pwd")
        if available is None:
            with pytest.raises(RuntimeError, match="No executable shell"):
                helper.call(request)
            return
        assert helper.call(request).command[0] == available


@pytest.mark.parametrize(
    ("code", "stdout", "stderr", "text"),
    [
        (0, "", "", "Command completed successfully."),
        (1, " output\n", "warning", "output"),
        (2, "", " error\n", "error"),
        (3, "", "", "Command failed with exit code 3."),
    ],
)
def test_result_preserves_output_and_summarizes_it(
    code: int, stdout: str, stderr: str, text: str
) -> None:
    result = ShellHelperTool().result(name="custom", output=ToolProcessOutput(code, stdout, stderr))
    assert result.name == "custom"
    assert result.status == ToolResultStatus.COMPLETED
    assert result.data == {"ok": code == 0, "exit_code": code, "stdout": stdout, "stderr": stderr}
    assert result.text == text

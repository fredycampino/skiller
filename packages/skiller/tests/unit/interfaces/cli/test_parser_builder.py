import argparse

import pytest

from skiller.interfaces.cli import parser_builder
from skiller.interfaces.cli.parser_builder import CliParserBuilder


def test_input_receive_parses_text() -> None:
    parsed = CliParserBuilder().build().parse_args(
        ["input", "receive", "run-1", "--text", "hello"]
    )
    assert vars(parsed) == {
        "command": "input", "input_command": "receive", "run_id": "run-1", "text": "hello",
    }


def test_input_receive_rejects_removed_wait_option() -> None:
    with pytest.raises(SystemExit) as exc:
        CliParserBuilder().build().parse_args(
            ["input", "receive", "run-1", "--text", "hello", "--wait"]
        )
    assert exc.value.code == 2


def test_run_parses_repeated_inputs_and_defaults() -> None:
    parsed = CliParserBuilder().build().parse_args(
        ["run", "@demo", "--arg", "name=demo", "--arg", "count=2"]
    )

    assert parsed.command == "run"
    assert parsed.flow_reference == "@demo"
    assert parsed.arg == ["name=demo", "count=2"]
    assert parsed.flow_file is None
    assert parsed.last is False
    assert parsed.logs is False
    assert parsed.detach is False


@pytest.mark.parametrize(
    "arguments",
    [[], ["input"], ["input", "receive", "run-1"], ["unknown"], ["run", "--unknown"]],
)
def test_invalid_arguments_exit_with_usage_error(arguments: list[str]) -> None:
    parser = CliParserBuilder().build()

    with pytest.raises(SystemExit) as exc:
        parser.parse_args(arguments)

    assert exc.value.code == 2


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [(["--help"], "input"), (["input", "receive", "--help"], "--text")],
)
def test_help_lists_commands_and_options(
    arguments: list[str], expected: str, capsys: pytest.CaptureFixture[str]
) -> None:
    parser = CliParserBuilder().build()

    with pytest.raises(SystemExit) as exc:
        parser.parse_args(arguments)

    assert exc.value.code == 0
    assert expected in capsys.readouterr().out


def test_missing_distribution_reports_unknown_version(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def missing_version(name: str) -> str:
        raise parser_builder.PackageNotFoundError(name)

    monkeypatch.setattr(parser_builder, "version", missing_version)
    parser = CliParserBuilder().build()

    with pytest.raises(SystemExit) as exc:
        parser.parse_args(["--version"])

    assert exc.value.code == 0
    assert capsys.readouterr().out == "skiller unknown\n"


def test_build_returns_independent_parsers() -> None:
    builder = CliParserBuilder()
    first = builder.build()
    second = builder.build()
    first.add_argument("--custom")

    assert isinstance(second, argparse.ArgumentParser)
    assert first is not second
    assert not hasattr(second.parse_args(["config"]), "custom")

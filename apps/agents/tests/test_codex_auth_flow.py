import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml

FLOW_DIR = Path(__file__).resolve().parents[1] / "auths/codex"


def run_auth(home, *args, model=""):
    return subprocess.run(
        [sys.executable, str(FLOW_DIR / "codex_auth.py"), *args],
        env={**os.environ, "HOME": str(home), "SKILLER_OPENAI_CODEX_MODEL": model},
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("model,expected", [("", "gpt-6-luna"), ("custom-model", "custom-model")])
def test_prepare_selection_uses_flow_model(tmp_path, model, expected):
    result = run_auth(tmp_path, "prepare-verify-config", model=model)
    assert result.returncode == 0, result.stderr
    assert result.stdout == expected
    selection = json.loads((tmp_path / ".skiller/settings/agent.tmp.json").read_text())
    assert selection == {"llm": {"provider": "codex", "model": expected}}


@pytest.mark.parametrize(
    "credentials,expected",
    [
        (None, "missing"),
        ({}, "missing"),
        ({"access_token": "test", "account_id": "account"}, "missing"),
        ({"access_token": "test", "account_id": "account", "expires_at": "invalid"}, "missing"),
        (
            {"access_token": "test", "account_id": "account", "expires_at": int(time.time()) - 1},
            "missing",
        ),
        (
            {
                "access_token": "test",
                "account_id": "account",
                "expires_at": int(time.time()) + 3600,
            },
            "ready",
        ),
    ],
)
def test_initial_check_routes_expired_credentials_to_authorization(tmp_path, credentials, expected):
    credentials_path = tmp_path / ".skiller/secrets/openai-codex.json"
    if credentials is not None:
        credentials_path.parent.mkdir(parents=True)
        credentials_path.write_text(json.dumps(credentials))
    flow = yaml.safe_load((FLOW_DIR / "codex.yaml").read_text())
    command = flow["steps"][0]["command"]
    command = command.replace("{{runtime.python}}", sys.executable)
    command = command.replace("{{flow.dir}}", str(FLOW_DIR))
    # Even an unsupported model cannot trigger remote verification in this step.
    result = subprocess.run(
        ["sh", "-c", command],
        env={
            **os.environ,
            "HOME": str(tmp_path),
            "SKILLER_OPENAI_CODEX_MODEL": "unsupported",
            "SKILLER_OPENAI_CODEX_CREDENTIALS_FILE": str(credentials_path),
            "SKILLER_OPENAI_CODEX_AUTH_STATE_DIR": str(tmp_path / "auth-state"),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == expected
    if credentials is not None:
        assert json.loads(credentials_path.read_text()) == credentials
    route = next(step for step in flow["steps"] if step.get("switch") == "route_codex_credentials")
    next_step = route["cases"].get(result.stdout, route["default"])
    assert next_step == ("require_credentials" if expected == "ready" else "explain_authorization")


def test_stream_error_preserves_provider_diagnostic(monkeypatch):
    import io
    import runpy
    import urllib.request

    auth = runpy.run_path(str(FLOW_DIR / "codex_auth.py"))
    event = {"type": "error", "message": "model is not supported"}
    stream = io.BytesIO(f"data: {json.dumps(event)}\n".encode())
    monkeypatch.setattr(urllib.request, "urlopen", lambda *args, **kwargs: stream)
    with pytest.raises(auth["AuthError"], match="model is not supported"):
        auth["post_codex_stream"](
            access_token="test", account_id="account", payload={"model": "unsupported"}
        )


@pytest.mark.parametrize(
    "platform,environment,controller,expected",
    [
        ("linux", {"SSH_CONNECTION": "remote"}, True, "unavailable"),
        ("linux", {"SSH_TTY": "/dev/pts/1", "DISPLAY": ":10"}, True, "unavailable"),
        ("linux", {}, True, "unavailable"),
        ("linux", {"DISPLAY": ":0"}, True, "available"),
        ("linux", {"WAYLAND_DISPLAY": "wayland-0"}, True, "available"),
        ("linux", {"DISPLAY": ":0"}, False, "unavailable"),
        ("darwin", {}, True, "available"),
        ("win32", {}, True, "available"),
    ],
)
def test_browser_availability(monkeypatch, capsys, platform, environment, controller, expected):
    import runpy
    import webbrowser

    def get_browser():
        if not controller:
            raise webbrowser.Error("no browser")
        return object()

    auth = runpy.run_path(str(FLOW_DIR / "codex_auth.py"))
    for key in ("SSH_CONNECTION", "SSH_TTY", "DISPLAY", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(key, raising=False)
    for key, value in environment.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(sys, "argv", ["codex_auth.py", "check-browser-availability"])
    monkeypatch.setattr(webbrowser, "get", get_browser)
    monkeypatch.setattr(webbrowser, "open", lambda *args: pytest.fail("opened browser"))
    assert auth["main"]() == 0
    assert capsys.readouterr().out == expected


@pytest.mark.parametrize("status", [403, 404, 401])
def test_device_authorization(tmp_path, monkeypatch, capsys, status):
    import runpy
    import urllib.parse

    monkeypatch.setenv("SKILLER_OPENAI_CODEX_AUTH_STATE_DIR", str(tmp_path / "state"))
    auth = runpy.run_path(str(FLOW_DIR / "codex_auth.py"))
    credentials = tmp_path / "test.json"
    calls = []
    sleeps = []

    def respond(request):
        calls.append(request.full_url)
        if request.full_url.endswith("/usercode"):
            return {"device_auth_id": "internal", "user_code": "TEST-ONLY", "interval": "2"}
        if len(calls) == 2:
            raise auth["HttpStatusError"](status_code=status, body="private")
        if request.full_url.endswith("/deviceauth/token"):
            return {"authorization_code": "code", "code_verifier": "verifier"}
        form = urllib.parse.parse_qs(request.data.decode())
        assert form["redirect_uri"] == ["https://auth.openai.com/deviceauth/callback"]
        assert form["code_verifier"] == ["verifier"]
        return {"access_token": "test", "refresh_token": "test", "expires_in": 600}

    namespace = auth["request_device_code"].__globals__
    monkeypatch.setitem(namespace, "read_http_json", respond)
    monkeypatch.setitem(namespace, "extract_chatgpt_account_id", lambda token: "test")
    monkeypatch.setattr(time, "sleep", sleeps.append)
    auth["request_device_code"](credentials)
    assert capsys.readouterr().out == "TEST-ONLY"
    if status == 401:
        with pytest.raises(auth["AuthError"], match="HTTP 401$"):
            auth["wait_device_authorization"](credentials)
        assert not credentials.exists()
        assert sleeps == []
    else:
        auth["wait_device_authorization"](credentials)
        assert sleeps == [2]
        assert json.loads(credentials.read_text())["redirect_uri"] == auth["DEVICE_REDIRECT"]
        assert credentials.stat().st_mode & 0o777 == 0o600
    assert not auth["pending_file"](credentials).exists()
    assert capsys.readouterr().out == ""

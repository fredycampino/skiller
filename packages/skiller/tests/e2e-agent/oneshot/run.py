import json
import os
import signal
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

CLI = [sys.executable, "-m", "skiller"]
FLOW = Path(__file__).with_name("agent.yaml").resolve()


def cli(*args: str) -> dict:
    result = subprocess.run([*CLI, *args], text=True, stdout=subprocess.PIPE, timeout=20)
    if result.returncode:
        raise RuntimeError(result.stdout)
    return json.loads(result.stdout)


def timeout(signum, frame) -> None:
    raise TimeoutError("Timed out waiting for oneshot events")


def run_case() -> str:
    command = "pwd"
    run = cli("run", str(FLOW))
    assert run["status"] == "WAITING", run
    run_id = run["run_id"]
    received = cli("input", "receive", run_id, "--text", f"Execute this command: {command}")
    after = str(received["sequence_after"])
    expected = [
        "AGENT_TOOL_CALL",
        "AGENT_TOOL_APPROVAL_REQUESTED",
        "AGENT_TOOL_APPROVAL_RESOLVED",
        "AGENT_TOOL_RESULT",
    ]
    call_id = approval_id = None
    stopped = False
    observer = subprocess.Popen(
        [*CLI, "observe", run_id, "--after", after], stdout=subprocess.PIPE, text=True
    )
    signal.alarm(120)
    try:
        for line in observer.stdout:
            frame = json.loads(line)
            if frame["kind"] == "stop":
                stopped = True
                assert frame["status"] == "succeeded", frame
                break
            if frame["kind"] != "event":
                continue
            event = frame["event"]
            kind = event["type"]
            if not kind.startswith("AGENT_TOOL_"):
                continue
            if not expected or kind != expected.pop(0):
                raise RuntimeError(f"Unexpected event: {kind}")
            payload = event["payload"]
            assert payload["tool"] == "oneshot"
            if kind == "AGENT_TOOL_CALL":
                call_id = payload["tool_call_id"]
            assert payload["tool_call_id"] == call_id
            if kind == "AGENT_TOOL_APPROVAL_REQUESTED":
                if payload["tool"] != "oneshot" or payload["args"] != {"command": command}:
                    raise RuntimeError("Unexpected approval request")
                approval_id = payload["approval_id"]
                response = cli("tool", "approve", run_id, approval_id)
                assert response["status"] == "ENQUEUED", response
            elif kind == "AGENT_TOOL_APPROVAL_RESOLVED":
                assert payload["approval_id"] == approval_id
                assert payload["resolution"] == "approved"
            elif kind == "AGENT_TOOL_RESULT":
                assert payload["status"] == "COMPLETED"
                assert payload["data"]["exit_code"] == 0
                assert payload["data"]["stdout"].strip() == str(Path.cwd())
        code = observer.wait(timeout=5)
        assert code == 0 and stopped and not expected, expected
        return run_id
    finally:
        signal.alarm(0)
        if observer.poll() is None:
            observer.kill()
            observer.wait()
        if not stopped:
            print(cli("status", run_id), file=sys.stderr)
            subprocess.run(
                [*CLI, "agent", "interrupt", run_id], stdout=subprocess.DEVNULL, timeout=10
            )


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, timeout)
    with TemporaryDirectory() as tmp:
        directory = Path(tmp).resolve()
        os.environ["SKILLER_DB_PATH"] = str(directory / "runtime.db")
        run_id = run_case()
        print(json.dumps({"status": "SUCCEEDED", "run_id": run_id}))

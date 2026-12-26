"""Smoke-test a portable Studio and agent against a private copy of a task.
Usage: python -B desktop/test_recovery.py "path/to/Bridge Studio" TASK_ID
Only the copy gets a new run. No editor, tunnel, clipboard or real key required.
"""

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import zipfile


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def verify(home, task, tmp):
    (agent,) = (home / "binaries/agent").glob("mcp-agent-v*.zip")
    root = tmp / "workspace"
    root.mkdir()
    original = home / "Workspace/projects.sqlite3"
    database = root / original.name
    with closing(sqlite3.connect(original.as_uri() + "?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(database)) as dst:
            src.backup(dst)
            expected = dst.execute(
                "SELECT seq,kind,body,parent FROM messages WHERE task=? ORDER BY seq DESC LIMIT 24",
                (task,),
            ).fetchall()[::-1]
            (rev,) = dst.execute(
                "SELECT max(rev) FROM revisions WHERE project=?", (task,)
            ).fetchone()
            assert rev, "Unknown task"
    env = dict(
        os.environ,
        STUDIO_CONFIG=str(tmp / "config"),
        STUDIO_DATA=str(root),
        STUDIO_AGENT=str(agent),
        STUDIO_ISOLATED="1",
        PYTHONUTF8="1",
    )
    process = subprocess.Popen(
        [home / "binaries/engine/engine.exe"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        env=env,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )

    def ask(action, **fields):
        process.stdin.write(json.dumps(dict(action=action, **fields)).encode() + b"\n")
        process.stdin.flush()
        result = json.loads(process.stdout.readline())
        assert "error" not in result, action
        return result["value"]

    try:
        ports = set()
        while len(ports) < 3:
            ports.add(free_port())
        ask(
            "save",
            options=dict(
                port=ports.pop(),
                tunnel="none",
                auto=False,
                blender=ports.pop(),
                unity=ports.pop(),
            ),
        )
        ask("start")
        for _ in range(120):
            status = ask("status")
            if status["address"] and not status["checking"]:
                break
            time.sleep(0.25)
        assert status["address"].startswith("http://127.0.0.1:")
        token = json.loads((tmp / "config/bridge.config.json").read_text())["token"]
        client = tmp / "client"
        with zipfile.ZipFile(agent) as z:
            z.extractall(client)

        def cli(*args, stdin=None):
            result = subprocess.run(
                [sys.executable, "-B", "mcp.py", *args],
                env=env,
                cwd=client,
                input=stdin,
                encoding="utf8",
                capture_output=True,
                timeout=40,
            )
            assert result.returncode == 0, (
                args[0],
                result.stderr.replace(token, "hidden")[:160]
                if args[0] == "connect"
                else "command failed",
            )
            return result

        cli("connect", "-", stdin="MCP-CONNECT " + status["address"] + "#" + token)
        resumed = json.loads(cli("session", "resume", task).stdout)
        assert resumed["rev"] == rev + 1
        handoff = resumed["handoff"]
        assert [
            (m["seq"], m["kind"], m["body"], m["parent"])
            for m in handoff["conversation"]
        ] == expected
        assert ask("load", id=task)["rev"] == rev + 1
        report = Path(ask("report", id=task)).read_text()
        assert token not in report
        assert all(
            set(r)
            <= {
                "id",
                "tool",
                "status",
                "started",
                "seconds",
                "http",
                "request_bytes",
                "reason",
            }
            for r in json.loads(report)["calls"]
        )
        binding = client / ".task-session.json"
        state = json.loads(binding.read_text())
        assert json.loads(cli("session", "handoff").stdout) == handoff
        brief = json.loads(cli("session", "resume", task, "--brief").stdout)
        assert brief["rev"] == rev + 1 and "spec" not in brief["data"]
        assert len(brief["handoff"]["conversation"]) == len(expected)
        assert ask("load", id=task)["rev"] == rev + 1
        for minutes in (8, 40, 55, 80):
            state["started"] = state["marked"] = time.time() - minutes * 60
            binding.write_text(json.dumps(state))
            notice = cli("session", "status").stderr
            assert "Checkpoint" in notice and "HANDOFF NOW" not in notice
        from base64 import b64decode

        # A tiny transparent PNG in the disposable exchange.
        image = root / "exchange" / "renders" / "frame.png"
        image.write_bytes(
            b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4//8/AwAI/AL+p5qgoAAAAABJRU5ErkJggg=="
            )
        )
        assert ask("review", names=["renders/frame.png"])["frames"][0]["size"] == [1, 1]
        assert json.loads(
            cli("file", "review", "sheet.jpg", "renders/frame.png").stdout
        )["frames"][0]["size"] == [1, 1]
        sample = client / "example.cs"
        sample.write_text("// generated test fixture")
        result = cli(
            "session",
            "mark",
            "-",
            "--sources",
            "example.cs",
            stdin=json.dumps(dict(verified="fixture", next="check")),
        )
        assert json.loads(result.stdout)["rev"] == rev + 2
        recorded = ask("load", id=task)["data"]["files"][-1]
        with zipfile.ZipFile(root / "exchange" / recorded) as z:
            assert z.read("example.cs") == sample.read_bytes()
        sample.write_text("// verified change")
        cli(
            "session",
            "mark",
            "-",
            stdin=json.dumps(
                dict(
                    verified="second",
                    next="verify",
                    plan=[dict(text="smoke", state="done")],
                )
            ),
        )
        saved = ask("load", id=task)["data"]
        assert (
            saved["source_archive"] != recorded and saved["plan"][0]["state"] == "done"
        )
        with zipfile.ZipFile(root / "exchange" / saved["source_archive"]) as z:
            assert z.read("example.cs") == sample.read_bytes()
        count = sum(x["calls"] for x in handoff["activity_since_checkpoint"])
        print(
            f"Restored temporary rev {rev + 1}, {len(expected)} messages, {count} calls since checkpoint. Report and reminders OK."
        )
    finally:
        process.stdin.close()
        process.wait(timeout=20)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("home", type=Path)
    parser.add_argument("task")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        verify(args.home.resolve(), args.task, Path(temp))

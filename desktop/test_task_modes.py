"""Exercise the Studio command with a disposable journal and in-memory clipboard."""
from pathlib import Path
import os
import secrets
import sys
import tempfile
from unittest.mock import patch


def check():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        os.environ.update(STUDIO_ISOLATED="1", STUDIO_CONFIG=str(root / "config"),
                          STUDIO_DATA=str(root / "workspace"),
                          STUDIO_AGENT=str(root / "bin/agent/kit.zip"))
        import engine
        import web_project
        db = engine.work.Journal(engine.DB)
        engine.cfg.update(proxy_port=52317, token=secrets.token_urlsafe(24))
        engine.state["address"] = engine.base()
        project = web_project.desktop(engine.ROOT, {"op": "new"})

        def send(task, web=False):
            spec = dict(task=task, mode="create", engine="blender", history=True, save=True)
            if web:
                spec["webProject"] = dict(stack=["HTML"], blender=True, edit=True)
            return engine.command(dict(action="task", id=task, spec=spec,
                                       text="{{BRIDGE_CONNECT}}", web=dict(root=project["root"], edit=True)))

        def grants():
            return [item["id"] for item in web_project.desktop(engine.ROOT, {"op": "grants"})]

        with patch.object(engine, "active", return_value=True), patch.object(engine, "connected", return_value=True), \
             patch.object(engine.work, "request", lambda base, token, body, redirect: db.dispatch(body)), \
             patch.object(engine, "clipboard", lambda value: value):
            assert send("first").startswith("MCP-CONNECT ")
            assert grants() == []
            assert send("site", True).startswith("MCP-WEB-V1 ")
            assert grants() == ["site"]
            with patch.object(engine, "clipboard", side_effect=ValueError("busy")):
                try:
                    send("second")
                except ValueError as exc:
                    assert str(exc) == "busy"
                else:
                    raise AssertionError("Expected clipboard failure")
            assert grants() == ["site"]
            line = send("second")
            assert line.startswith("MCP-CONNECT ")
            assert engine.mcp.parse_connection(line) == (engine.base(), engine.cfg["token"])
            assert grants() == ["site"]
            print("Editor -> Web -> editor, clipboard failure and retry OK")


if __name__ == "__main__":
    check()

from pathlib import Path
import tempfile, os, json, subprocess, time, socket, urllib.request, sys


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


root = Path(__file__).parent
exe = root / "binaries/engine/engine.exe"
with tempfile.TemporaryDirectory() as t:
    env = {
        **os.environ,
        "STUDIO_CONFIG": t + "/config",
        "STUDIO_DATA": t + "/workspace",
        "STUDIO_AGENT": str(root / "binaries/agent/mcp-agent-v7.0.zip"),
        "STUDIO_ISOLATED": "1",
    }
    p = subprocess.Popen(
        [exe],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        env=env,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )

    def ask(action, **fields):
        p.stdin.write(json.dumps(dict(action=action, **fields)).encode() + b"\n")
        p.stdin.flush()
        out = json.loads(p.stdout.readline())
        assert not out.get("error"), out
        return out["value"]

    try:
        assert len(ask("skills")) == 120
        assert ask("skill", name=ask("skills")[0])
        opts = ask("status")["options"]
        opts.update(
            port=port(), tunnel="none", auto=False, blender=port(), unity=port()
        )
        if "--live" in sys.argv:
            opts.update(auto=True, blender=port(), unity=8080)
        ask("save", options=opts)
        src = Path(t) / "Notes.txt"
        src.write_text("asset")
        ask("import", group="references", paths=[str(src)])
        time.sleep(0.2)
        assert len(ask("files")) == 1
        assert ask("preview", name=src.name, group="references")["text"] == "asset"
        for act in ("start", "restart"):
            ask(act)
            for _ in range(160):
                status = ask("status")
                if status["address"] and not status["checking"]:
                    break
                time.sleep(0.25)
            print(
                act, status["active"], status["address"], status["editors"], flush=True
            )
            if "--live" in sys.argv:
                assert all(
                    status["editors"][e]["status"] == "ready"
                    for e in ["blender", "unity"]
                )
            assert status["address"] and status["active"]
            assert "#" not in json.dumps(status)
            if act == "start":
                token = json.loads((Path(t) / "config/bridge.config.json").read_text())[
                    "token"
                ]
                body = dict(
                    op="save",
                    id="sample",
                    rev=0,
                    data=dict(task="Test", next="next", state="active", verified="ok"),
                )
                req = urllib.request.Request(
                    status["address"] + "/work",
                    data=json.dumps(body).encode(),
                    headers={"Authorization": "Bearer " + token},
                )
                assert json.load(urllib.request.urlopen(req))["rev"] == 1
            assert ask("projects")[0]["project"] == "sample"
            assert ask("load", id="sample")["data"]["verified"] == "ok"
        ask("stop")
        assert not ask("status")["active"]
    finally:
        p.stdin.close()
        p.wait(12)
    print("Studio smoke OK")

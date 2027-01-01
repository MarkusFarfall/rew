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
        "STUDIO_AGENT": str(root / "binaries/agent/mcp-agent-v12.28.zip"),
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
        runner=ask("executor",op="status")
        assert not runner["busy"] and not runner["job"] and not runner["models"]
        preview = ask("task_preview", spec=dict(task="Проверить перезапуск", engine="unity",
                                                 mode="edit", hints=dict(plan=dict(goal="Проверить баланс"))))
        assert "Записать состояние до действия" in preview
        if "--web" in sys.argv:
            def web(op,**fields):
                key=ask("web",op=op,**fields)["key"]
                for _ in range(400):
                    r=ask("web",op="poll",key=key)
                    if not r.get("pending"):return r["value"]
                    time.sleep(.2)
                raise RuntimeError("web timeout")
            npm_project=web("vite")
            assert "vite" in npm_project["stack"] and "build" in npm_project["scripts"]
            assert (Path(npm_project["root"])/"package-lock.json").is_file()
            project=web("new")
            live=web("start",root=project["root"])
            assert live.startswith("http://127.0.0.1:")
            with urllib.request.urlopen(live+"/main.js",timeout=4) as response:
                assert b"document" in response.read()
            status=web("liveStatus",root=project["root"])
            assert status["owned"] and status["url"]==live
            assert web("liveStop",root=project["root"],expected=live)
            assert not web("liveStatus",root=project["root"])["url"]
            rendered=web("preview",root=project["root"],width=390)
            assert rendered["report"]["ok"] and rendered["image"].startswith("iVBOR")
            starter=web("three")
            assert "three" in starter["stack"]
            shot=web("preview",root=starter["root"],width=800)
            assert shot["report"]["ok"] and shot["report"]["layout"]["canvas"],shot["report"]["issues"]
            print("Packaged Web preview OK",flush=True)
        routes = ask("nyx_api")
        assert routes["slots"] == dict(v2="empty",v3="empty",legacy="empty")
        assert not any(routes["routes"].values())
        assert not routes["backup"]
        assert not ask("nyx_api",op="configure",backup=False)["backup"]
        assert not ask("signals")["items"]
        assert len(ask("skills")) == 185
        assert ask("skill", name=ask("skills")[0])
        opts = ask("status")["options"]
        opts.update(
            port=port(), tunnel="none", auto=False, blender=port(), unity=port(),
            babylon_mode="read" if "--babylon" in sys.argv else "off"
        )
        if "--live" in sys.argv:
            opts.update(auto=True, blender=port(), unity=8080)
        ask("save", options=opts)
        src = Path(t) / "Notes.txt"
        src.write_text("asset")
        ask("import", group="references", paths=[str(src)])
        def wait_for_reference(name):
            for _ in range(100):
                if any(item["name"]==name and item["group"]=="references" for item in ask("files")):
                    return
                time.sleep(.05)
            raise AssertionError("Reference import timed out: "+name)
        wait_for_reference(src.name)
        assert len(ask("files")) == 1
        assert ask("preview", name=src.name, group="references")["text"] == "asset"
        # Exercise Pillow inside the frozen engine, including builds without numpy.
        import base64, struct
        icon=(root/"icons"/"icon.png").resolve()
        ask("import", group="references", paths=[str(icon)])
        wait_for_reference(icon.name)
        for thumb in (True,False):
            value=ask("preview",name=icon.name,group="references",thumb=thumb)["image"]
            assert value.startswith("data:image/png;base64,")
            data=base64.b64decode(value.split(",",1)[1],validate=True)
            width,height=struct.unpack(">II",data[16:24])
            assert 0<width<=(110 if thumb else 1000) and 0<height<=(100 if thumb else 700)
        print("Packaged PNG previews OK",flush=True)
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
                assert not ask("trace")
                sample=dict(op="begin",id="hub",spec=dict(task="hub",mode="create",history=True),run="a"*32)
                request=urllib.request.Request(status["address"]+"/work",data=json.dumps(sample).encode(),headers={"Authorization":"Bearer "+token})
                with urllib.request.urlopen(request) as response:
                    assert json.load(response)["rev"]==2
                assert not ask("companion",id="hub")["settings"]["auto"]
                ask("companion",id="hub",mode="save",priority="doors",limit=0,auto=False)
                assert ask("companion",id="hub")["settings"]["priority"]=="doors"
                import zipfile
                sandbox=Path(t)/"workflow"
                agent=Path(env["STUDIO_AGENT"])
                if "--babylon" in sys.argv:
                    agent=agent.with_name("mcp-agent-v12.28.zip")
                with zipfile.ZipFile(agent) as bundle:
                    bundle.extractall(sandbox)
                def invoke(*args, stdin=None):
                    res=subprocess.run([sys.executable,"-B","mcp.py",*args],cwd=sandbox,input=stdin,
                        encoding="utf8",env={**os.environ,"PYTHONUTF8":"1"},capture_output=True,timeout=120)
                    assert not res.returncode,(args[0],res.stderr.replace(token,"hidden")[:180])
                    return res.stdout
                invoke("connect","-",*(["--backend","babylon"] if "--babylon" in sys.argv else []),stdin="MCP-CONNECT "+status["address"]+"#"+token)
                if "--web" in sys.argv:
                    sys.path.insert(0,str(root.resolve().parent))
                    import web_project
                    base=Path(t).resolve()/"workspace"
                    web_project.grant(base,"hub",dict(root=project["root"],edit=True,build=True,environment=True,commands=True),
                                      dict(history=True,mode="create",save=True,webProject=dict(environment=True,commands=True)))
                    with zipfile.ZipFile(agent) as preview_zip:
                        preview_zip.extractall(sandbox)
                    invoke("session","resume","hub","--brief")
                    overview=json.loads(invoke("web","overview"))
                    assert overview["environment"] and overview["commands"] and "npm" in overview["tooling"]["tools"]
                    result=json.loads(invoke("web","exec","npmversion","-",stdin='{"argv":["npm","--version"]}'))["result"]
                    assert result["ok"] and result["output"].strip()[0].isdigit(),result
                    print("Packaged project command OK",flush=True)
                    assert json.loads(invoke("web","server","local1"))["result"]["running"]
                    assert web("liveStatus",root=project["root"],id="hub")["owned"]
                    assert not json.loads(invoke("web","server","local2","-",stdin='{"action":"stop"}'))["result"]["running"]
                    if "--environment" in sys.argv:
                        pkg=dict(private=True,scripts=dict(test="node --version"))
                        batch=dict(files=[dict(path="package.json",before=None,text=json.dumps(pkg))])
                        invoke("web","apply","manifest","-",stdin=json.dumps(batch))
                        invoke("web","deps","install","-",stdin='{"add":["vite@8.4.6","react@19.3.1"]}')
                        assert json.loads(invoke("web","run","npmtest","-",stdin='{"script":"test"}'))["result"]["ok"]
                        assert json.loads(invoke("web","server","dev"))["result"]["bound"]
                        assert web("liveStatus",root=project["root"],id="hub")["kind"]=="vite"
                        print("Packaged agent npm install, script and desktop binding OK",flush=True)
                    before=json.loads(invoke("web","read","main.js"))["sha256"]
                    data=dict(files=[dict(path="main.js",before=before,text="document.querySelector('#app').textContent='test'")])
                    invoke("web","apply","write1","-",stdin=json.dumps(data))
                    scenario=dict(steps=[dict(op="text",selector="#app",value="test")])
                    check=json.loads(invoke("web","check","verify1","-","web.png",stdin=json.dumps(scenario)))
                    assert check["result"]["ok"] and web_project.sha(sandbox/"web.png")==check["result"]["sha256"]
                    invoke("web","restore","undo","write1")
                    assert json.loads(invoke("web","hash","main.js"))["sha256"]==before
                    assert ask("web",op="revoke",id="hub")
                    print("Packaged agent /work Web checks OK",flush=True)
                legacy=Path(t)/"legacy"
                with zipfile.ZipFile(root.parent/"mcp-agent-v12.3.zip") as bundle:
                    bundle.extractall(legacy)
                previous=subprocess.run([sys.executable,"-B","mcp.py","connect","-"],cwd=legacy,
                    input="MCP-CONNECT "+status["address"]+"#"+token,encoding="utf8",
                    env={**os.environ,"PYTHONUTF8":"1"},capture_output=True,timeout=120)
                assert previous.returncode==0,"12.3 compatibility"
                assert "doors" in invoke("session","resume","hub","--brief")
                assessment=json.loads(invoke("session","assess"))
                assert assessment["assessment"]["criteria"][0]["id"]=="outcome"
                assert json.loads(invoke("session","assess"))["rev"]==assessment["rev"]
                print("Packaged session assess OK",flush=True)
                assert "since_checkpoint" in invoke("session","recover")
                if "--babylon" in sys.argv:
                    assert status["babylonMode"]=="read"
                    tools=invoke("tools","--backend","babylon","--refresh")
                    assert "get_active_scene" in tools and "run_agent_script" not in tools
                    assert "meshCount" in invoke("babylon","overview")
                    snap=ask("snapshot",editors=["babylon"])
                    assert "meshCount" in snap["babylon"],list(snap["babylon"])
                    assert "babylon" in invoke("session","recover")
                    log=(Path(env["STUDIO_DATA"])/"logs/babylon.jsonl").read_text("utf8")
                    assert token not in log and "arguments" not in log
                    events=[json.loads(row) for row in log.splitlines()]
                    assert any(row["event"]=="ready" for row in events)
                    assert any(row["event"]=="finish" and row["tool"]=="get_active_scene"
                               and row["receipt"] and row["outcome"]=="ok" for row in events)
                    print("Babylon live tool discovery, read access, snapshot, receipts and logs OK",flush=True)
                (sandbox/"steps.json").write_text(json.dumps(dict(id="check",steps=[["outputs"],["session","handoff","--brief"]])))
                assert "doors" in invoke("workflow","run","steps.json")
                assert len(json.loads(invoke("workflow","status","check"))["records"])==2
                target=Path(t)/"Отдельные работы"
                target.mkdir()
                ask("output_save",mode="custom",custom=str(target))
                assert Path(json.loads(invoke("outputs","--prepare"))["project"])==target/"hub"
                export=Path(env["STUDIO_DATA"])/"exchange/exports/model.glb"
                export.write_bytes(b"sample")
                assert Path(json.loads(invoke("deliver","exports/model.glb"))["path"]).read_bytes()==b"sample"
                assert (target/"hub/model.glb").read_bytes()==b"sample"
                bound=json.loads((sandbox/".task-session.json").read_text())
                render="job-0123456789abcdef"
                req=urllib.request.Request(status["address"]+"/work",
                    data=json.dumps(dict(op="folder",run=bound["run"],render_id=render)).encode(),
                    headers={"Authorization":"Bearer "+token})
                with urllib.request.urlopen(req) as resp:
                    assert Path(json.load(resp))==Path(env["STUDIO_DATA"])/"exchange"
                retry=urllib.request.Request(status["address"]+"/work",
                    data=json.dumps(dict(op="folder",run=bound["run"],render_id=render,retry=True)).encode(),
                    headers={"Authorization":"Bearer "+token})
                with urllib.request.urlopen(retry) as resp:
                    assert json.load(resp)==dict(owned=True,folder=str(Path(env["STUDIO_DATA"])/"exchange"))
                print("Packaged retry ownership OK",flush=True)
                for _ in range(32):
                    observed=ask("summary",id="hub").get("recovery") or {}
                    if observed.get("files"): break
                    time.sleep(1)
                assert observed["render_ids"]==[render]
                assert Path(observed["files"][0]["path"])==target/"hub/model.glb"
                assert render in invoke("session","handoff","--brief")
                print("Packaged recovery journal OK",flush=True)
                prefs=ask("critic",id="hub")["prefs"]
                prefs["mode"]="auto"
                ask("critic",id="hub",prefs=prefs)
                out=json.loads(invoke("session","mark","-",stdin=json.dumps(dict(verified="sample",next="test",review_stage="doors"))))
                assert out["critic"]["state"]=="no_frames",out
                assert out["state"]=="active"
                prefs["mode"]="off"
                ask("critic",id="hub",prefs=prefs)
                assert ask("critic",op="applyDefaults",options=dict(model=prefs["model"],mode="off",enabled=False),include="hub")==1
                assert ask("critic",id="hub")["linked"]
                print("Critic without frames and shared preferences OK")
                invoke("session","finish","-",stdin=json.dumps(dict(verified="test",next="none")))
                report=ask("dialog",id="hub")
                assert report["data"]["state"]=="active" and report["data"]["close_request"]=="finish"
                assert ask("dialog",id="hub",decision="approve",rev=report["rev"])["data"]["state"]=="done"
                print("Packaged workflow + handoff + approval OK")
                if "--live" in sys.argv:
                    for idx, (tool, args) in enumerate(
                        [
                            (
                                "blender.execute_blender_code",
                                {"code": "print('studio-trace')"},
                            ),
                            ("unity.manage_scene", {"action": "get_active"}),
                            (
                                "unity.manage_scene",
                                {
                                    "action": "get_hierarchy",
                                    "parent": "__MISSING_STUDIO_77__",
                                },
                            ),
                        ]
                    ):
                        job = dict(
                            op="submit", id="trace" + str(idx), tool=tool, args=args
                        )
                        headers = {"Authorization": "Bearer " + token}

                        def send(payload):
                            req = urllib.request.Request(
                                status["address"] + "/work",
                                data=json.dumps(payload).encode(),
                                headers=headers,
                            )
                            return json.load(urllib.request.urlopen(req))

                        send(job)
                        for _ in range(80):
                            time.sleep(0.15)
                            if (
                                send(dict(op="result", id=job["id"]))["status"]
                                != "running"
                            ):
                                break
                        time.sleep(0.2)
                        rows = ask("trace")
                        assert len(rows) == idx + 1, rows
                        item = ask("trace", uid=rows[0]["uid"])
                        print(item["tool"], item["http"], item["status"])
                        assert item["status"] == ("failed" if idx == 2 else "returned")
                        if idx == 0:
                            assert (
                                "studio-trace" in item["code"]
                                and "studio-trace" in item["response"]
                            )
                        assert token not in json.dumps(item)
                    assert not ask("trace", clear=True)
                    snap=ask("snapshot",editors=["unity","blender"])
                    print("Snapshot fields", {k:list(v) for k,v in snap.items()})
                    ask("alerts",enabled=False)
                    assert "objects" in snap["blender"] and "name" in snap["unity"]
                    import zipfile
                    client = Path(t) / "client"
                    with zipfile.ZipFile(env["STUDIO_AGENT"]) as archive:
                        archive.extractall(client)
                    def cli(*args, stdin=None):
                        result = subprocess.run(
                            [sys.executable, "-B", "mcp.py", *args],
                            cwd=client, input=stdin, encoding="utf8",
                            env={**os.environ, "PYTHONUTF8": "1"},
                            capture_output=True, timeout=35,
                        )
                        assert result.returncode == 0, (args[0], result.stderr.replace(token, "hidden")[:250])
                        return result.stdout
                    line = "MCP-CONNECT " + status["address"] + "#" + token
                    cli("connect", "-", stdin=line)
                    cli("session", "begin", "plane", "-", stdin=json.dumps(dict(task="Inspect scene", history=True, save=False, mode="edit")))
                    ask("dialog", id="plane",kind="message",text="Scene?",nonce="b"*24)
                    cli("call", "unity.manage_scene", '{"action":"get_active"}')
                    msg=ask("dialog", id="plane")["messages"][0]
                    assert msg["delivered"]
                    cli("session","reply",str(msg["seq"]),"Checked")
                    assert not ask("dialog",id="plane")["pending"]
                    assert json.loads(cli("session", "status"))["recent_calls"][0]["status"] == "returned"
                    cli("connect", "-", stdin=line)
                    cli("session", "resume", "plane")
                    for op in ("mark", "finish"):
                        cli("session", op, "-", stdin=json.dumps(dict(verified="scene inspected", next="none")))
                    assert ask("summary", id="plane")["data"]["verified"] == "scene inspected"
                    assert any(a["reply"] for a in ask("activity"))
                    assert len(ask("dialog",id="plane")["timeline"])>=4
                    report=Path(ask("report",id="plane")).read_text()
                    assert token not in report and "unity.manage_scene" in report and "request_bytes" in report
                    print("Client resume OK")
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

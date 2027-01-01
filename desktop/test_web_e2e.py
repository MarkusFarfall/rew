"""Opt-in Web Preview + Nyxos test. Use run(secret, fixture_folder), no CLI key."""
import hashlib, json, os, secrets, socket, subprocess, sys, tempfile, time, urllib.request, zipfile
from pathlib import Path
import test_web_live as live
import companion, critic, web_project

def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        return sock.getsockname()[1]

def run(secret,fixtures,archive=None):
    with tempfile.TemporaryDirectory(prefix="Studio Web QA ") as tmp:
        t=Path(tmp).resolve()
        root=Path(__file__).resolve().parent
        if archive:
            with zipfile.ZipFile(archive) as z:
                z.extractall(t)
            root=t/"Bridge Studio"
        ws=t/"Workspace"
        cfg=t/"Config"
        kit=root/"binaries/agent/mcp-agent-v12.28.zip"
        env={**os.environ,"STUDIO_DATA":str(ws),"STUDIO_CONFIG":str(cfg),"STUDIO_ISOLATED":"1",
             "STUDIO_AGENT":str(kit),"PYTHONUTF8":"1"}
        for name in ("NODE_PATH","PYTHONPATH"):env.pop(name,None)
        p=subprocess.Popen([root/"binaries/engine/engine.exe"],cwd=root,stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
        def ask(action,**fields):
            p.stdin.write(json.dumps(dict(action=action,**fields)).encode()+b"\n")
            p.stdin.flush()
            out=json.loads(p.stdout.readline())
            if out.get("error"):raise RuntimeError(action+": "+out["error"].replace(secret,"[private]")[:150])
            return out["value"]
        try:
            ticket=ask("nyx_api",op="verify",slot="v2",key=secret,save=False)["ticket"]
            for _ in range(240):
                r=ask("nyx_api",op="poll",ticket=ticket)
                if not r.get("busy"):break
                time.sleep(.25)
            assert "data" in r,"v2 unavailable"
            routes=ask("nyx_api")["routes"]
            assert routes.get(companion.HAIKU)
            opts=ask("status")["options"]
            opts.update(port=port(),tunnel="none",auto=False,blender=port(),unity=port(),babylon_mode="off")
            ask("save",options=opts)
            ask("start")
            for _ in range(160):
                s=ask("status")
                if s["address"] and not s["checking"]:break
                time.sleep(.25)
            address=s["address"]
            assert address.startswith("http://127.0.0.1:")
            token=json.loads((cfg/"bridge.config.json").read_text("utf8"))["token"]
            spec=json.loads((fixtures/"ui.json").read_text("utf8"))
            name="web-e2e"
            db=ws/"projects.sqlite3"
            data=json.dumps(dict(op="prepare",id=name,spec=spec)).encode()
            req=urllib.request.Request(address+"/work",data=data,headers={"Authorization":"Bearer "+token})
            with urllib.request.urlopen(req,timeout=15) as resp:assert json.load(resp)["created"]
            # Emulate Studio dispatch below the clipboard boundary. Never replace a user's clipboard.
            project=t/"demo"
            project.mkdir()
            (project/"index.html").write_text(live.html().replace("localStorage.size='m'",""),encoding="utf8")
            web_project.grant(ws,name,dict(root=str(project),edit=True,input=True),spec)
            assert critic.initialize_task(db,name,dict(model=companion.HAIKU,budget=150000,enabled=True,
                         mode="auto",cadence="balanced"),routes)
            def client(folder):
                with zipfile.ZipFile(kit) as z:z.extractall(folder)
                def invoke(*args,stdin=None,ok=True):
                    res=subprocess.run([sys.executable,"-B","mcp.py",*args],cwd=folder,env=env,
                            input=stdin,encoding="utf8",capture_output=True,timeout=230)
                    if ok!=bool(res.returncode==0):
                        raise AssertionError((args[0],res.returncode,res.stderr.replace(token,"[private]")[:210]))
                    return res.stdout
                payload=address+" "+token
                invoke("connect","-",stdin="MCP-WEB-V1 "+payload+" "+hashlib.sha256(payload.encode()).hexdigest()[:12])
                return invoke
            invoke=client(t/"first")
            invoke("session","begin",name,"-","--brief",stdin=json.dumps(spec))
            assert json.loads(invoke("web","overview"))["edit"]
            steps=[dict(op="click",selector="#m"),dict(op="state",selector="body",attr="data-size",value="m"),
                   dict(op="reload"),dict(op="state",selector="body",attr="data-size",value="m")]
            scenario=json.dumps(dict(width=1100,height=800,steps=steps))
            report=json.loads(invoke("web","check","broken","-","broken.png",stdin=scenario,ok=False))["result"]
            if "ok" not in report:raise AssertionError(str(report)[:260])
            assert not report["ok"] and report["issues"][0]["step"]==4
            mark=dict(verified="Страница открылась. Выбор сброшен после перезагрузки.",next="Исправить сохранение размера",web_checks=["broken"])
            response=json.loads(invoke("session","mark","-",stdin=json.dumps(mark)))
            assert response["browser_checks"][0]["failures"][0]["step"]==4
            live.log("MARK",response["critic"]["state"],response["browser_checks"])
            verdict=json.loads(invoke("session","await-review","190"))
            live.log("VERDICT",verdict["state"],(verdict.get("summary") or verdict.get("answer",""))[:320])
            with companion.connection(db) as conn:
                row=conn.execute("SELECT cost,state,note FROM critiques").fetchone()
                live.log("API",dict(row))
                assert row["cost"]>0 and row["state"] in ("unknown","fix") and not row["note"]
            assert verdict["state"]!="pass"
            panel=ask("critic",id=name)
            assert not panel["browser"][0]["ok"]
            invoke("session","inbox")
            invoke=client(t/"second")
            resumed=invoke("session","resume",name,"--brief")
            assert "broken" in resumed
            before=json.loads(invoke("web","hash","index.html"))["sha256"]
            change=dict(files=[dict(path="index.html",before=before,text=live.html())])
            invoke("web","apply","persist","-",stdin=json.dumps(change))
            invoke("session","mark","-",stdin=json.dumps(mark),ok=False)
            result=json.loads(invoke("web","check","confirmed","-","ok.png",stdin=scenario))["result"]
            assert result["ok"]
            mobile=json.loads(invoke("web","check","phone","-","phone.png",stdin=json.dumps(dict(width=390,height=844,steps=steps))))["result"]
            assert mobile["ok"]
            mark.update(web_checks=["confirmed","phone"],verified="После перезагрузки размер M сохранён при 1100 и 390 px. Проверены оба экрана.",next="Сверить визуальный результат")
            saved=json.loads(invoke("session","mark","-",stdin=json.dumps(mark)))
            assert saved["browser_checks"][0]["ok"]
            invoke("session","mark","-",stdin=json.dumps(mark))
            second=json.loads(invoke("session","await-review","190"))
            live.log("SECOND",second["state"],(second.get("summary") or second.get("answer",""))[:150])
            with companion.connection(db) as conn:
                counts=conn.execute("SELECT state,cost FROM critiques").fetchall()
                live.log("JOBS",list(map(tuple,counts)))
                assert len(counts)==2 and counts[-1]["cost"]>0 and counts[-1]["state"] in ("pass","fix","unknown")
            assert ask("critic",id=name)["browser"][0]["ok"]
            live.log("OK: packaged CLI, localhost /work, V2, stale proof, new session, corrected state")
        finally:
            try:ask("stop")
            finally:
                p.stdin.close()
                try:p.wait(20)
                except subprocess.TimeoutExpired:p.kill();p.wait()

"""Offline scripted executor. Use a trusted AirLab fixture with npm ci and its Studio spec."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import web_project


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def run(tmp, fixture, spec):
    ws, cfg, site = tmp/"Workspace", tmp/"Config", tmp/"site"
    site.mkdir()
    for file in ("index.html", "main.js", "package.json", "package-lock.json"):
        shutil.copyfile(fixture/file, site/file)
    for folder in ("node_modules", "public"):
        shutil.copytree(fixture/folder, site/folder)
    shutil.copyfile(HERE/"studio-scene.mjs", site/"studio-scene.mjs")
    kit = HERE/"binaries/agent/mcp-agent-v12.28.zip"
    env = dict(os.environ, STUDIO_CONFIG=str(cfg), STUDIO_DATA=str(ws), STUDIO_ISOLATED="1",
               STUDIO_AGENT=str(kit), PYTHONUTF8="1", NO_PROXY="127.0.0.1,localhost")
    for key in ("NODE_PATH","PYTHONPATH","BRIDGE_BASE_URL","BRIDGE_TOKEN"):
        env.pop(key, None)
    engine = subprocess.Popen([HERE/"binaries/engine/engine.exe"], cwd=tmp, env=env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)

    def ask(action, **kw):
        engine.stdin.write(json.dumps(dict(action=action, **kw)).encode()+b"\n")
        engine.stdin.flush()
        answer = json.loads(engine.stdout.readline())
        assert "error" not in answer, action
        return answer["value"]

    try:
        opts = ask("status")["options"]
        opts.update(port=port(), tunnel="none", auto=False, blender=port(), unity=port(), babylon_mode="off")
        ask("save", options=opts)
        ask("start")
        for _ in range(200):
            status = ask("status")
            if status["address"] and not status["checking"]:
                break
            time.sleep(.25)
        address = status["address"].rstrip("/")
        assert address.startswith("http://127.0.0.1:")
        token = json.loads((cfg/"bridge.config.json").read_text("utf8"))["token"]
        name = "air-test"
        # Same prepare/grant boundary as desktop task creation, without using the OS clipboard.
        req = urllib.request.Request(address+"/work", data=json.dumps(dict(op="prepare", id=name, spec=spec)).encode(),
                                     headers={"Authorization":"Bearer "+token})
        with urllib.request.urlopen(req, timeout=10) as r:
            assert json.load(r)["created"]
        web_project.grant(ws, name, dict(root=str(site), edit=True, build=True, input=True, environment=True), spec)
        prefs = ask("critic", id=name)["prefs"]
        prefs["mode"] = "off"
        ask("critic", id=name, prefs=prefs)

        def client(label):
            folder = tmp/label
            with zipfile.ZipFile(kit) as archive:
                archive.extractall(folder)
            def invoke(*args, data=None, raw=False, failure=False):
                result = subprocess.run([sys.executable,"-B","mcp.py",*args], cwd=folder, env=env,
                                        input=data if isinstance(data,str) else json.dumps(data),
                                        encoding="utf8", capture_output=True, timeout=150)
                if args[:2] == ("web","repair") and result.returncode:
                    print(result.stdout.replace(token,"[hidden]")[:1000],flush=True)
                    for attempt in json.loads(result.stdout)["attempts"]:
                        detail=invoke("web","status",attempt["job"],failure=True)["result"]
                        print([i for i in detail.get("network",[]) if "three.module" in i["path"]],detail.get("timeline",[])[:4],flush=True)
                assert (result.returncode != 0) == failure, (args[:2],result.stderr.replace(token,"[hidden]")[:160])
                return result.stdout if raw else json.loads(result.stdout)
            payload = address+" "+token
            invoke("connect","-",data="MCP-WEB-V1 "+payload+" "+hashlib.sha256(payload.encode()).hexdigest()[:12],raw=True)
            return invoke

        cli = client("first")
        cli("session","begin",name,"-","--brief",data=spec,raw=True)
        overview = cli("web","overview")
        assert overview["environment"] and not overview["commands"]
        assert cli("web","server","start")["result"]["bound"]
        scene = dict(op="scene",selector="#device",meshes=True,targets=["Panel","Core","Rotor","Flap","Arm","Guide"])
        steps = [dict(op="visible",selector='#view[data-progress="0"]'),scene,dict(op="click",selector="#on"),
                 dict(op="state",selector="#view",attr="data-power",value="true"),dict(op="click",selector="#open"),
                 dict(op="state",selector="#view",attr="data-progress",value="100"),dict(op="click",selector="#rest"),
                 dict(op="state",selector="#view",attr="data-progress",value="0"),dict(scene,sameTransforms=1)]
        check = dict(width=1440,height=900,steps=steps)
        broken = cli("web","check","before","-","before.png",data=check,failure=True)["result"]
        assert "transform drift Rotor" in str(broken["issues"]), broken["issues"]
        assert broken["diagnosis"]["category"]=="three.transform",broken["diagnosis"]
        print("Packaged Edge detected rotor drift",flush=True)
        source = cli("web","read","main.js")
        def candidate(expression):
            text = source["text"].replace("rotor.rotation.x=fan","rotor.rotation.x="+expression)
            text = text.replace("Math.round(progress*100)","progress*100")
            return [dict(path="main.js",before=source["sha256"],text=text)]
        if "--executor" in sys.argv:
            from unittest.mock import Mock
            from executor import Executor,HAIKU,RESERVE
            routes=Mock()
            routes.status.return_value={"routes":{HAIKU:["v2"]}}
            def edits(value):
                items=[dict(find="rotor.rotation.x=fan",replace="rotor.rotation.x="+value),
                       dict(find="Math.round(progress*100)",replace="progress*100")]
                return dict(studio_cost=300,content=[dict(type="text",text=json.dumps(dict(edits=items)))])
            routes.for_model.return_value.side_effect=[edits("running?fan:Math.min(fan,0.1)"),edits("running?fan:0")]
            runner=Executor(ws,routes)
            runner.handle(dict(op="start",task="Reset rotor after power cycle",project=name,file="main.js",
                               model="auto",limit=2,share=True,consent=True,reserve=RESERVE,requirements=steps))
            runner.worker.join(320)
            j=runner.job
            assert j["state"]=="done",(j["state"],j["note"],j["history"])
            assert j["used"]==2 and len(j["checks"])==2
            first,final=[r["job"] for r in j["history"]]
            assert cli("web","status",first,failure=True)["result"]["restored"]
            report=cli("web","status",final)
            assert report["result"]["desktopVerified"] and report["result"]["steps"][-1]["transforms"]["maxDelta"]==0
            runner.handle(dict(op="share",id=j["id"],target=name))
            assert any("Исполнитель" in m["body"] for m in ask("dialog",id=name)["messages"])
            print("Executor Web grant, rollback, mobile and desktop and handoff OK",flush=True)
        else:
            final="repair-try2"
            report = cli("web","repair","repair","-","fixed.png",
                     data=dict(candidates=[candidate("running?fan:Math.min(fan,0.1)"),candidate("running?fan:0")],check=check))
            assert report["ok"] and report["attempts"][0]["restored"]
            assert "transform drift Rotor" in str(report["attempts"][0]["issues"]),report["attempts"]
            assert report["attempts"][1]["issues"] == []
        assert report["result"]["steps"][-1]["transforms"]["maxDelta"] == 0
        print("Two attempts, rollback and exact recovery OK",flush=True)
        cli("web","build","prod")
        proof = cli("web","check","mobile","-","mobile.png",data=dict(check,width=390,height=844,build="prod"))["result"]
        assert proof["ok"] and not proof["pixels"]["uniform"]
        progress = dict(verified="mobile production check",next="Inspect unverified requirements",
                        quality_checks=[dict(id="outcome.three",target="Three.js",state="verified",
                                            comparisons=[dict(label="Rotor maxDelta",expected=0,actual=report["result"]["steps"][-1]["transforms"]["maxDelta"])],
                                            evidence=final+" and mobile rendered 6 named objects; maxDelta=0")])
        marked = cli("session","mark","-",data=progress)
        assert len(marked["outcome_report"]) == 8
        second = client("second")
        second("session","resume",name,"--brief",raw=True)
        outcomes=second("session","assess")["assessment"]["outcomes"]
        assert next(x for x in outcomes if x["id"]=="outcome.three")["comparisons"][0]["match"]
        assert second("web","status",final)["result"]["verified"]
        assert second("web","read","main.js")["text"] == candidate("running?fan:0")[0]["text"]
        assert not second("web","server","stop","-",data=dict(action="stop"))["result"]["running"]
        finish = second("session","finish","-",data=dict(verified="browser evidence",next="Check unresolved items"))
        assert len(finish["finish_deferred"]) == 7 and "outcome.three" not in finish["finish_deferred"]
        assert not finish.get("critic") and "close_request" not in ask("dialog",id=name)["data"]
        print("Client reconnect, production, seven open requirements and deferred finish OK",flush=True)
    finally:
        engine.stdin.close()
        engine.wait(25)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="Air RC ") as temp:
        run(Path(temp).resolve(),Path(sys.argv[1]).resolve(),json.loads(Path(sys.argv[2]).read_text("utf8")))

"""Opt-in integration. Real npm and loopback servers in empty disposable projects."""
import json
import sys
import time
import tempfile
import threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import web_environment as env
import web_runtime as runtime
import web_project as web
import work


def exercise(ws,kind):
    db=work.Journal(ws/"projects.sqlite3")
    run="a"*32
    project=web.desktop(ws,dict(op="empty"))
    root=Path(project["root"])
    target=dict(edit=True,build=True,environment=True,commands=True,input=True)
    spec=dict(task="test",mode="create",history=True,save=True,webProject=target)
    db.dispatch(dict(op="begin",id="demo",spec=spec,run=run))
    web.grant(ws,"demo",dict(root=str(root),**target),spec)
    def send(op,jid=None,**params):
        return web.dispatch(db.path,dict(action=op,job=jid,params=params,run=run))
    def job(op,jid,missing_audio=False,**params):
        result=send(op,jid,**params)
        for _ in range(3600):
            if result["state"]!="running":break
            if op=="server":env.serve_pending(db.path)
            time.sleep(.15)
            result=send("status",jid)
        if missing_audio:
            report=result["result"]
            errors=report["issues"]
            assert result["state"]=="done" and not report["ok"]
            assert any(i["kind"]=="http" and i["detail"]=="404 /missing.wav" for i in errors),errors
            assert all(i["kind"] in ("http","console") and "404" in i["detail"] for i in errors),errors
            assert len(report["steps"])==len(params["steps"])
            print("Missing recording detected, fallback and controls verified",flush=True)
            return report
        assert result["state"]=="done" and result["result"].get("ok"),str({k:v for k,v in (result["result"] or {}).items() if k in ("error","diagnosis","issues","conflicts")})[:1200]
        print(kind,op,jid,"OK",flush=True)
        return result["result"]
    assert send("overview")["environment"]
    properties=dict(template="three" if kind=="air" else kind)
    if kind=="react":
        properties.update(add=["clsx"],dev=["@types/react"])
    job("deps","init",**properties)
    assert send("overview")["commands"]
    job("exec","versions",argv=["npm","ls","--depth=0"])
    if kind=="react":
        assert (root/"node_modules/clsx").exists()
        assert send("deps","init",**properties)["state"]=="done"
        job("deps","change",remove=["clsx"],add=["three@0.188.0"])
        assert not (root/"node_modules/clsx").exists() and (root/"node_modules/three").exists()
        pkg=json.loads((root/"package.json").read_text())
        pkg["scripts"]["test"]="node -e \"process.exit(0)\""
        (root/"package.json").write_text(json.dumps(pkg))
        job("run","tests",script="test")
    steps=[]
    if kind=="air":
        from planner_asset_fixture import prepare
        steps=prepare(ws,root,sys.argv[2])
    job("server","start")
    initial=web.live_status(ws,root,dict(id="demo"))
    assert initial["owned"] and initial["url"] and not initial["needsBind"]
    if kind in ("react","next","fiber","next-fiber"):
        steps=[dict(op="click",selector="#demo"),dict(op="text",selector="#demo",value="Coral" if "fiber" in kind else "Clicks 1")]
    job("check","dev",steps=steps,width=800)
    job("server","restart",action="restart")
    job("server","stop",action="stop")
    assert not web.live_status(ws,root,dict(id="demo"))["url"]
    job("build","production")
    if kind=="air":
        failed=[dict(op="click",selector="#missing"),dict(op="text",selector="#status",value="Recording unavailable"),*[dict(step,sameTransforms=step["sameTransforms"]+2) if "sameTransforms" in step else step for step in steps[:-1]]]
        job("check","missing",missing_audio=True,steps=failed,build="production",width=390)
    job("check","final",steps=steps,build="production",width=1440 if kind=="air" else 800)

if __name__=="__main__":
    for kind in (["air"] if sys.argv[1:2]==["air"] else sys.argv[1:] or env.TEMPLATES):
        with tempfile.TemporaryDirectory(prefix="Studio npm ",ignore_cleanup_errors=True) as temp:
            try:exercise(Path(temp).resolve(),kind)
            finally:runtime.shutdown()

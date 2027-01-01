"""Opt-in test on a disposable copy of AirLab with an already checked Blender export."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import web_cli
import web_environment as env
import web_project as web
import web_runtime as runtime
import work


def exercise(ws, root, checked):
    db=work.Journal(ws/"projects.sqlite3")
    run="a"*32
    target=dict(environment=True,edit=True,input=True,build=True,blender=True)
    spec=dict(task="Check saved project",mode="create",history=True,save=True,webProject=target)
    db.dispatch(dict(op="begin",id="demo",spec=spec,run=run))
    web.grant(ws,"demo",dict(root=str(root),**target),spec)
    def send(q):
        return web.dispatch(db.path,q)
    def job(op,name,**params):
        r=send(dict(action=op,job=name,params=params,run=run))
        for _ in range(600):
            if r["state"]!="running":break
            if op=="server":env.serve_pending(db.path)
            time.sleep(.2)
            r=send(dict(action="status",job=name,run=run))
        assert r["state"]=="done",r
        result=r["result"]
        assert result.get("ok",True),str(result.get("issues",result))[:500]
        print(op,name,"OK",flush=True)
        return result

    report=json.loads((checked/"report.json").read_text())
    assert report["ok"]
    src=ws/"Projects/demo/checked.blend"
    asset=ws/"exchange/checked.glb"
    for file,original in [(src,checked/src.name),(asset,checked/report["asset"])]:
        file.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(original,file)
    model=root/"public/device.glb"
    js=root/"main.js"
    before=web.sha(model)
    change=dict(path="public/device.glb",asset=asset.name,sha256=report["sha256"],before=before)
    assert before!=change["sha256"]
    fault=ws/"fault"
    fault.mkdir()
    def interrupt():
        raise ValueError("stop before replace")
    try:
        web.mutate(root,fault,dict(files=[change]),ws,interrupt)
    except ValueError as exc:
        assert str(exc)=="stop before replace",exc
    else:raise AssertionError("missing failure")
    assert web.sha(model)==before
    print("Pre-replacement failure preserved working GLB",flush=True)
    shutil.copyfile(Path(__file__).with_name("studio-scene.mjs"),root/"studio-scene.mjs")
    job("server","start")
    live=web.live_status(ws,root,dict(id="demo"))
    assert live["owned"] and live["url"] and not live["needsBind"]
    scene=dict(op="scene",selector="#device",object="Panel",meshes=True,targets=["Panel","Core","Rotor","Flap","Arm","Guide"])
    def state(n):
        return dict(op="state",selector="#view",attr="data-progress",value=str(n))
    steps=[state(0),scene,dict(op="click",selector="#open"),state(100),
           dict(op="click",selector="#rest"),state(0),dict(scene,sameTransforms=1,tolerance=1e-7)]
    check=dict(steps=steps,width=1440,height=900)
    original=js.read_text("utf8")
    # Real fixture bug: after switching off, Rotor retains the last powered angle.
    fixed=original.replace("rotor.rotation.x=fan","rotor.rotation.x=running?fan:0")
    fixed=fixed.replace("String(Math.round(progress*100))","String(progress*100)")
    assert fixed!=original
    page=root/"index.html"
    layout=page.read_text("utf8").replace("7vw,110px","6vw,94px")
    changes=[dict(path="main.js",before=web.sha(js),text=fixed),
             dict(path="index.html",before=web.sha(page),text=layout)]
    steps[2:2]=[dict(op="click",selector="#on"),dict(op="state",selector="#view",attr="data-power",value="true")]
    options=dict(candidates=[[change],[change,*changes]],check=check)
    out=io.StringIO()
    try:
        with contextlib.redirect_stdout(out):web_cli.cli(["repair","air",json.dumps(options),str(root.parent/"proof.png")],run,send,json.loads)
    except SystemExit:
        print(out.getvalue()[:1500])
        raise
    answer=json.loads(out.getvalue())
    print(answer["attempts"],flush=True)
    assert answer["attempts"][0]["restored"] and "transform drift" in str(answer["attempts"])
    assert js.read_text("utf8")==fixed and web.sha(model)==change["sha256"]
    job("link","pair",path=change["path"],asset=change["sha256"],src=report["src"],blend=src.name)
    for width,height in [(390,844),(1440,900)]:
        r=job("check","dev"+str(width),width=width,height=height,steps=steps)
        assert r["exports"][0]["fresh"] and not r["pixels"]["uniform"]
        print(width,r["steps"][-1]["transforms"],r["pixels"],flush=True)
    if len(sys.argv)>3:
        dest=Path(sys.argv[3])
        dest.mkdir(exist_ok=False)
        for f in ("index.html","main.js","studio-scene.mjs","public/device.glb"):
            (dest/f).parent.mkdir(exist_ok=True)
            shutil.copyfile(root/f,dest/f)
    job("server","stop",action="stop")
    job("build","production")
    job("check","final",build="production",**check)


if __name__=="__main__":
    # Never mutate a supplied project. Copy installed dependencies too.
    with tempfile.TemporaryDirectory(prefix="air731-",ignore_cleanup_errors=True) as tmp:
        base=Path(tmp).resolve()
        ws=base/"workspace"
        ws.mkdir()
        root=base/"site"
        shutil.copytree(sys.argv[1],root,ignore=lambda path,names: ["dist",".git"] if Path(path)==Path(sys.argv[1]) else [])
        try:exercise(ws,root,Path(sys.argv[2]).resolve())
        finally:runtime.shutdown()

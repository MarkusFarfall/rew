"""Smoke installed npm packages, dependencies, route checks and isolated production."""
import json,sys,tempfile,os,time,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import web_project as w,web_runtime as runtime

def run(folder):
    with tempfile.TemporaryDirectory(prefix="Два проекта ") as d:
        t=Path(d).resolve()
        for kind in ("vite","next"):
            ws=t/"work"
            ws.mkdir(exist_ok=True)
            root=t/kind
            root.mkdir()
            pkg=json.loads((folder/"package.json").read_text("utf8"))
            lock=json.loads((folder/"package-lock.json").read_text("utf8"))
            if kind=="vite":
                del pkg["dependencies"]["next"]
                lock["packages"][""]["dependencies"]=pkg["dependencies"]
            (root/"package.json").write_text(json.dumps(pkg))
            (root/"package-lock.json").write_text(json.dumps(lock))
            if kind=="next":
                (root/"pages").mkdir()
                (root/"pages/catalog.jsx").write_text("export default function Page(){return <h1>Demo</h1>}")
            else:
                (root/"index.html").write_text('<div id="root"></div><script type="module" src="/main.jsx"></script>')
                (root/"main.jsx").write_text("""import React from "react";import{createRoot} from "react-dom/client";createRoot(document.querySelector('#root')).render(<h1>Demo</h1>)""")
            installed=runtime.install(root,ws)
            assert installed["ok"],installed
            print(kind,"installed",flush=True)
            import work
            db=work.Journal(ws/(kind+".sqlite3"))
            spec=dict(task="QA web",mode="edit",save=True,history=True)
            runid=("a" if kind=="vite" else "b")*32
            db.dispatch(dict(op="begin",id=kind,spec=spec,run=runid))
            def send(action,job,params):
                return w.dispatch(db.path,dict(action=action,job=job,run=runid,params=params))
            def job(action,jid,**params):
                answer=send(action,jid,params)
                for _ in range(2100):
                    if answer["state"]!="running":break
                    time.sleep(.1)
                    answer=send("status",jid,{})
                assert answer["state"]=="done",answer
                return answer["result"]
            for prod in (False,):
                if prod:
                    res=runtime.once(runtime.command(root)[1]+["build"],root,ws)
                    assert res["ok"],res
                try:
                    info=runtime.launch(root,ws,prod)
                    print(info,flush=True)
                    w.grant(ws,kind,dict(root=str(root),url=info["url"],edit=True,build=True),spec)
                    r=job("check","dev",path="/catalog",steps=[dict(op="text",selector="h1",value="Demo")],record=True)
                    print(r.get("review_hint"), list(p.name for p in root.iterdir()),flush=True)
                    scenario=send("scenario",None,dict(job="dev"))
                    build=job("build","compile")
                    assert build["ok"], build
                    final=job("check","release",build="compile",**scenario)
                    print(kind,"production replay",final["ok"],final["issues"][:3],flush=True)
                    assert final["ok"]
                    print(kind,prod,r["ok"],r["issues"][:3],flush=True)
                    assert r["ok"], r.get("review_hint")
                finally:runtime.shutdown()
                for _ in range(40):
                    try:w.server_identity(info["url"])
                    except ValueError:break
                    time.sleep(.05)
                else:raise AssertionError("server survived")
if __name__=="__main__":run(Path(sys.argv[1]))

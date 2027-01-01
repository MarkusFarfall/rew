"""Extract each preview twice. No writes to registry, user's history or live installation."""
from pathlib import Path
import tempfile, os, subprocess, sys, zipfile, json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import work

release=Path(__file__).resolve().parent/"release"
def test(setup):
    with tempfile.TemporaryDirectory(prefix="Studio storage ") as d:
        folder=Path(d).resolve()
        def extract(version="7.4.1"):
            if setup:
                subprocess.run([r"C:\Program Files\7-Zip\7z.exe","x","-y","-o"+str(folder),str(release/f"Bridge-Studio-{version}-Setup.exe")],stdout=subprocess.DEVNULL,check=True)
            else:
                with zipfile.ZipFile(release/f"Bridge-Studio-{version}-Portable.zip") as z:z.extractall(folder)
            return next(folder.rglob("binaries/engine/engine.exe")).parents[2]
        root=extract("6.9.2")
        default=(folder/"user" if setup else root)/"Workspace"
        default.parent.mkdir(exist_ok=True)
        pointer=default.parent/"workspace.path"
        ws=folder/"Диск с проектами"
        ws.mkdir()
        pointer.write_text(str(ws),"utf8")
        project=ws/"Projects"/"Web"/"index.html"
        project.parent.mkdir(parents=True)
        project.write_bytes(b"keep")
        db=work.Journal(ws/"projects.sqlite3")
        db.dispatch(dict(op="begin",id="demo",spec=dict(task="storage check",mode="edit",history=True,save=True),run="a"*32))
        def verify(offline,agent="12.28"):
            env={**os.environ,"STUDIO_AGENT":str(root/f"binaries/agent/mcp-agent-v{agent}.zip"),"STUDIO_DATA":str(default),"STUDIO_ISOLATED":"1"}
            env["STUDIO_CONFIG"]=str(folder/"QAConfig")
            for name in ("PYTHONPATH","NODE_PATH"):env.pop(name,None)
            p=subprocess.Popen([root/"binaries/engine/engine.exe"],cwd=root,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                def ask(action):
                    p.stdin.write(json.dumps(dict(action=action)).encode()+b"\n")
                    p.stdin.flush()
                    return json.loads(p.stdout.readline())
                storage=ask("storage")["value"]
                assert bool(storage["warning"])==offline
                works=ask("projects")
                if offline:
                    assert works.get("error") and not (default/"projects.sqlite3").exists()
                else:
                    assert Path(storage["path"])==ws and works["value"][0]["project"]=="demo"
                    assert project.read_bytes()==b"keep"
                assert pointer.read_text("utf8")==str(ws)
            finally:
                p.stdin.close()
                p.wait(20)
        verify(False,"12.20")
        assert root==extract("7.0.0")
        verify(False,"12.21")
        assert root==extract("7.1.0")
        verify(False,"12.22")
        assert root==extract("7.2.0")
        verify(False,"12.23")
        assert root==extract("7.3.0")
        verify(False,"12.24")
        assert root==extract("7.3.1")
        verify(False,"12.25")
        assert root==extract("7.3.2")
        verify(False,"12.26")
        assert root==extract("7.4.0")
        verify(False,"12.27")
        assert root==extract()
        verify(False)
        assert root==extract()
        hidden=folder/"offline"
        assert ws.parent==hidden.parent==folder
        ws.rename(hidden)
        try:verify(True)
        finally:hidden.rename(ws)
        verify(False)
        assert root==extract("6.9.2")
        verify(False,"12.20")
        print("Setup" if setup else "Portable","extraction, missing directory, history and return OK",flush=True)
if __name__=="__main__":
    for setup in [False,True]:test(setup)

"""Smoke the extracted preview on a fresh path without touching the user's Studio."""
import sys, shutil, tempfile, time, subprocess, os, json, zipfile, hashlib, base64
from pathlib import Path

archive=Path(__file__).resolve().parent/"release/Bridge-Studio-7.4.0-Portable.zip"
if "--preview" in sys.argv:
    archive=archive.with_name("Bridge-Studio-7.4.0-Preview.zip")
with tempfile.TemporaryDirectory(prefix="Тест Web ") as tmp:
    target=Path(tmp).resolve()
    if "--setup" in sys.argv:
        exe=archive.with_name("Bridge-Studio-7.4.0-Setup.exe")
        subprocess.run([r"C:\Program Files\7-Zip\7z.exe","x","-y","-o"+str(target),str(exe)],check=True,stdout=subprocess.DEVNULL)
        root=next(target.rglob("binaries/engine/engine.exe")).parents[2]
        assert not (root/"portable.flag").exists()
        with zipfile.ZipFile(archive) as z:
            for p in (root/"binaries").rglob("*"):
                if p.is_file():assert z.read("Bridge Studio/"+p.relative_to(root).as_posix())==p.read_bytes(),p
    else:
        with zipfile.ZipFile(archive) as z:
            z.extractall(target)
        root=target/"Bridge Studio"
        assert (root/"WEB-PROMPTS-2026.md").read_bytes()==(archive.parents[2]/"docs/WEB-PROMPTS-2026.md").read_bytes()
        assert (root/"PREVIEW.txt").exists()==("--preview" in sys.argv)
    assert not (root/"web-preview.flag").exists()
    assert sorted(p.name for p in (root/"binaries/agent").iterdir())==["mcp-agent-v12.26.zip"]
    env={**os.environ,"STUDIO_CONFIG":str(root/"Config"),"STUDIO_DATA":str(root/"Workspace"),"STUDIO_AGENT":str(root/"binaries/agent/mcp-agent-v12.26.zip"),"STUDIO_ISOLATED":"1"}
    env.pop("NODE_PATH",None)
    env.pop("PYTHONPATH",None)
    p=subprocess.Popen([root/"binaries/engine/engine.exe"],cwd=root,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        def ask(**q):
            p.stdin.write(json.dumps({"action":"web",**q}).encode()+b"\n")
            p.stdin.flush()
            r=json.loads(p.stdout.readline())
            assert not r.get("error"),r
            return r["value"]
        def run(**q):
            key=ask(**q)["key"]
            for _ in range(320):
                r=ask(op="poll",key=key)
                if not r.get("pending"):return r["value"]
                time.sleep(.25)
            raise AssertionError("timeout")
        assert ask(action="updates")["current"]=="7.4.0"
        # Recover a recorded, paid proposal without any API keys in the extracted build.
        import sqlite3
        from contextlib import closing
        sample=dict(id="7"*24,task="offline recovery",model="glm-5.3-flash",state="checking",
                    used=1,limit=1,spent=224,held=0,history=[],answers=[],note="",path="",checks=[],
                    charges=[224],pending=dict(html="<main>Studio resume</main>",
                    steps=[dict(op="text",selector="main",value="Studio resume")]))
        with closing(sqlite3.connect(root/"Workspace/executor.sqlite3")) as db,db:
            db.execute("CREATE TABLE runs (id TEXT PRIMARY KEY,body TEXT NOT NULL)")
            db.execute("INSERT INTO runs VALUES (?,?)",(sample["id"],json.dumps(sample)))
        status=ask(action="executor",op="status")
        assert not status["models"] and status["job"]["state"]=="paused"
        ask(action="executor",op="resume",id=sample["id"])
        for _ in range(600):
            status=ask(action="executor",op="status")
            if not status["busy"]:break
            time.sleep(.25)
        job=status["job"]
        assert job["state"]=="done" and job["charges"]==[224] and job["used"]==1,job
        assert all(c["ok"] for c in job["checks"]) and len(job["checks"])==2
        print("Packaged executor resume without API or repeated charge OK")
        webskills=[s for s in ask(action="skills") if s.startswith("web-")]
        assert len(webskills)==15 and "web-npm" in webskills
        print("15 Web skills OK")
        proj=run(op="three")
        if "STUDIO_TEST_ASSEMBLY" in os.environ:
            project=Path(proj["root"])
            shutil.copyfile(Path(os.environ["STUDIO_TEST_ASSEMBLY"])/"draco.glb",project/"assembly.glb")
            (project/"model.json").write_text('{"asset":"./assembly.glb"}')
            print("embedded Draco viewer")
        assert Path(proj["root"]).is_relative_to(root/"Workspace/Projects")
        for width in (390,1280):
            r=run(op="preview",root=proj["root"],width=width)
            assert r["report"]["ok"],r["report"]["issues"]
            assert hashlib.sha256(base64.b64decode(r["image"])).hexdigest()==r["report"]["sha256"]
            print(width,r["report"]["layout"]["canvas"],r["report"]["elapsedMs"])
    finally:
        p.stdin.close()
        p.wait(15)

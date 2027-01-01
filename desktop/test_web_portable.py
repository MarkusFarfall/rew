"""Smoke the extracted preview on a fresh path without touching the user's Studio."""
import sys, shutil, tempfile, time, subprocess, os, json, zipfile, hashlib, base64
from pathlib import Path

archive=Path(__file__).resolve().parent/"release/Bridge-Studio-7.3.1-Portable.zip"
if "--preview" in sys.argv:
    archive=archive.with_name("Bridge-Studio-7.3.1-Preview.zip")
with tempfile.TemporaryDirectory(prefix="Тест Web ") as tmp:
    target=Path(tmp).resolve()
    if "--setup" in sys.argv:
        exe=archive.with_name("Bridge-Studio-7.3.1-Setup.exe")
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
    assert sorted(p.name for p in (root/"binaries/agent").iterdir())==["mcp-agent-v12.25.zip"]
    env={**os.environ,"STUDIO_CONFIG":str(root/"Config"),"STUDIO_DATA":str(root/"Workspace"),"STUDIO_AGENT":str(root/"binaries/agent/mcp-agent-v12.25.zip"),"STUDIO_ISOLATED":"1"}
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
        assert ask(action="updates")["current"]=="7.3.1"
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

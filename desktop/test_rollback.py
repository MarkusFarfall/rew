"""On Windows use real 6.9.2 engine and swap script in a private installation."""
import os, subprocess, sys, tempfile, shutil, zipfile, json
from pathlib import Path
from unittest.mock import patch
import history_recovery
import studio_rollback as rollback
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import work

base=Path(__file__).resolve().parent

def run(portable, packaged):
    with tempfile.TemporaryDirectory(prefix="Откат [Тест] ") as temp:
        folder=Path(temp)
        home=folder/"Bridge Studio"
        name=rollback.PORTABLE if portable else rollback.INSTALLED
        if packaged:
            if portable:
                with zipfile.ZipFile(base/"release/Bridge-Studio-7.3.1-Portable.zip") as z:
                    z.extractall(folder)
            else:
                subprocess.run([r"C:\Program Files\7-Zip\7z.exe","x","-y","-o"+str(home),
                                str(base/"release/Bridge-Studio-7.3.1-Setup.exe")],check=True,stdout=subprocess.DEVNULL)
        else:
            shutil.copytree(base/"binaries/recovery",home/"binaries/recovery")
            (home/name).write_bytes(b"current")
            if portable:(home/"portable.flag").touch()
        current=(home/name).read_bytes()
        default=(home if portable else folder/"user")/"Workspace"
        default.parent.mkdir(exist_ok=True)
        root=folder/"Проекты [D]"
        root.mkdir()
        ptr=default.parent/"workspace.path"
        ptr.write_text(str(root),"utf8")
        db=work.Journal(root/"projects.sqlite3")
        db.dispatch(dict(op="begin",id="keep",spec=dict(task="Сохранить",mode="edit",history=True,save=True),run="a"*32))
        files=[root/"Projects/Web/index.html",root/"exchange/main.blend",home/"user.txt",root/"WebStudio/demo.json",home/"binaries/note.md"]
        for f in files:
            f.parent.mkdir(exist_ok=True,parents=True)
            f.write_bytes(b"untouched")
        def engine(ver):
            env=dict(os.environ,STUDIO_AGENT=str(home/f"binaries/agent/mcp-agent-v{ver}.zip"),
              STUDIO_APP_EXE=name,STUDIO_DATA=str(default),STUDIO_CONFIG=str(folder/"config"),STUDIO_ISOLATED="1")
            commands=[dict(action="storage"),dict(action="projects")]
            if ver=="12.25":
                commands.append(dict(action="upgrade",rollback="6.8.0",confirm=True))
                commands.append(dict(action="upgrade",rollback="6.9.2"))
            proc=subprocess.run([home/"binaries/engine/engine.exe"],env=env,cwd=home,capture_output=True,
                input=b"".join(json.dumps(c).encode()+b"\n" for c in commands),check=True,timeout=30)
            values=[json.loads(line) for line in proc.stdout.splitlines()]
            assert Path(values[0]["value"]["path"])==root
            assert values[1]["value"][0]["project"]=="keep"
            assert all(x.get("error") for x in values[2:])
        if packaged:engine("12.25")
        def prepare():return rollback.prepare(home,root,portable,name,history_recovery)
        if not packaged:
            with patch("studio_rollback.shutil.disk_usage",return_value=type("Disk",(),{"free":0})):
                try:prepare()
                except ValueError as e:assert "МиБ" in str(e)
                else:raise AssertionError("no disk check")
            with patch.object(rollback,"ARCHIVE","0"*64):
                try:prepare()
                except ValueError as e:assert "Повреждён" in str(e)
                else:raise AssertionError("no digest check")
        stage,index=prepare()
        assert history_recovery.check_db(stage/"history",True)["count"]==1
        def swap(expected):
            env=dict(os.environ,STUDIO_ROOT=str(home),STUDIO_STAGE=str(stage),STUDIO_INDEX=index,STUDIO_EXE=name,
                STUDIO_WORKSPACE=str(root),STUDIO_PARENT="9999991",STUDIO_ENGINE="9999992",STUDIO_SWAP_TEST="1")
            p=subprocess.run(["powershell","-NoProfile","-NonInteractive","-Command",rollback.SWITCH],
                             env=env,capture_output=True,timeout=50)
            err=stage/"error.txt"
            assert p.returncode==expected,(p.returncode,p.stderr[:500],err.read_bytes() if err.exists() else None)
            if expected:
                print(err.read_text("utf8",errors="replace") if err.exists() else p.stderr[:300],flush=True)
                assert (home/name).read_bytes()==current
                assert files[-1].read_bytes()==b"untouched"
            assert ptr.read_text("utf8")==str(root) and not default.exists()
            for f in files[:-1]:assert f.read_bytes()==b"untouched"
        if not packaged:
            shot=stage/"next"/name
            original=shot.read_bytes()
            shot.write_bytes(b"broken")
            swap(1)
            shot.write_bytes(original)
            # Lock binaries so the first move must be reversed.
            import ctypes
            k=ctypes.WinDLL("kernel32",use_last_error=True)
            k.CreateFileW.restype=ctypes.c_void_p
            h=k.CreateFileW(str(home/"binaries"),0x80000000,3,None,3,0x02000000,None)
            assert h!=ctypes.c_void_p(-1).value
            try:swap(1)
            finally:k.CloseHandle(ctypes.c_void_p(h))
            assert not (stage/"previous"/name).exists()
            (stage/"previous").rmdir()
        swap(0)
        assert (stage/"previous"/name).read_bytes()==current
        assert (stage/"previous/binaries/note.md").read_bytes()==b"untouched"
        assert (home/"portable.flag").is_file()==portable
        engine("12.20")
        print(name,"rollback OK",flush=True)

for mode in (True,False):run(mode,"--packaged" in sys.argv)

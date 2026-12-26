"""Small, ordered workflows. The receipt stays in the agent sandbox."""
from pathlib import Path
import json
import re
import time
import hashlib
import contextlib
import io
import os

OPS = {"unity": "guard push wait-ready check clean run shots review inspect-objects build tests test-result pull",
       "blender": "audit run review", "project": "inspect", "file": "review get stat",
       "session": "mark handoff", "outputs": ""}
READ = {"unity guard","unity wait-ready","unity check","unity clean","unity test-result","project inspect","blender audit","file stat","session handoff","outputs"}
EXAMPLE = {"id":"room-v3","steps":[["unity","guard","Assets/Room.unity"],["unity","push","@files.json"],
    ["unity","wait-ready"],["unity","clean"],["unity","guard","Assets/Room.unity"],["unity","review","room-v3.jpg","Main Camera"]]}
def run(args, dispatch, root, binding):
    if not args or args==["help"]:
        print("workflow run FILE.json | status ID | resume FILE.json (read-only interruption only). Use your actual paths. JSON example:")
        return print(json.dumps(EXAMPLE))
    if len(args)!=2 or args[0] not in ("run","resume","status"):
        raise ValueError("workflow help")
    status=args[0]=="status"
    spec={} if status else json.loads(Path(args[1]).read_text("utf-8-sig"))
    ident=args[1] if status else spec.get("id","") if isinstance(spec,dict) else ""
    if not isinstance(ident,str) or not re.fullmatch("[a-zA-Z0-9_-]{1,60}",ident):
        raise ValueError("Choose a unique id (letters, numbers, - or _)")
    folder=root/".workflows"
    folder.mkdir(mode=0o700,exist_ok=True)
    path=folder/(ident+".json")
    if status:
        return print(path.read_text("utf8"))
    steps=spec.get("steps")
    if not isinstance(steps,list) or not 1<=len(steps)<=24:
        raise ValueError("Expected 1–24 steps")
    for step in steps:
        if (not isinstance(step,list) or not step or not all(isinstance(s,str) and s and len(s)<=512 for s in step)
            or step[0] not in OPS or "--backend" in step or (step!=["outputs"] and
            (len(step)<2 or step[1] not in OPS[step[0]].split()))):
            raise ValueError("Unsupported step. See workflow help")
    key=hashlib.sha256(json.dumps([spec,binding],sort_keys=True).encode()).hexdigest()
    import sqlite3
    with contextlib.closing(sqlite3.connect(folder/"locks.sqlite",timeout=0)) as lock:
        try:
            lock.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError:
            raise ValueError("Another workflow is running. Use workflow status ID.")
        if args[0]=="resume":
            log=json.loads(path.read_text("utf8"))
            if log["key"]!=key: raise ValueError("Workflow or session changed")
            if log["records"] and log["records"][-1]["state"]!="returned":
                if log["records"][-1]["op"] not in READ:
                    raise ValueError("Uncertain side effects. Inspect actual files, scene and receipts. Start remaining steps under a fresh id.")
                log["records"].pop()
        else:
            log=dict(id=ident,key=key,records=[])
            with path.open("x",encoding="utf8") as f: json.dump(log,f)
        def save():
            tmp=path.with_suffix(".tmp")
            with tmp.open("w",encoding="utf8") as f:
                json.dump(log,f)
                f.flush()
                os.fsync(f.fileno())
            tmp.replace(path)
        for i in range(len(log["records"]),len(steps)):
            step=steps[i]
            rec=dict(index=i+1,op=" ".join(step[:2]),state="unconfirmed",started=time.time())
            log["records"].append(rec)
            save()
            print(f"[{ident} {i+1}/{len(steps)}] {rec['op']}",flush=True)
            out=io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    dispatch(step[0],step[1:])
            except (Exception,SystemExit) as exc:
                print(out.getvalue()[-1800:])
                raise ValueError(f"Stopped. workflow status {ident} · inspect before retrying. {str(exc)[:550]}") from None
            rec.update(state="returned",seconds=round(time.time()-rec["started"],2))
            save()
            s=out.getvalue().strip()
            print(s if len(s)<=2400 else s[:1100]+"\n…\n"+s[-1100:],flush=True)
        print("Steps returned. Verify outputs before claiming completion.")

def cameras(ws, unpack, failed):
    code="""var names=new System.Collections.Generic.List<string>();
foreach(var c in UnityEngine.Camera.allCameras)if(c.isActiveAndEnabled && c.cameraType==UnityEngine.CameraType.Game)names.Add(c.name);
names.Sort(); return string.Join("\\n",names.ToArray());"""
    names=unpack(ws.call("unity.execute_code",dict(action="execute",code=code)),failed)["result"].splitlines()
    if not names or len(set(names))!=len(names) or len(names)>8:
        raise ValueError("Specify 1–8 unique active camera names after the JPEG path")
    return names

def clean(ws, unpack, failed):
    result=unpack(ws.call("unity.read_console",{"action":"get","types":["error"],"count":12}),failed)
    if not isinstance(result,list) or result:
        print(json.dumps(result,ensure_ascii=False)[:1200])
        raise ValueError("No clean Unity console confirmed. Inspect errors (including old ones).")
    print("No errors returned. This does not verify scene behavior.")


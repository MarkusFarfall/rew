"""Transport for the Studio Web preview. See WEB.md."""
import base64
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
import sys
import time


def cli(args,run,send,read):
    if not run:
        raise ValueError("Open the Studio Web task via session begin/resume first")
    def call(action,job=None,params=None):
        return send(dict(op="web",run=run,wait=action=="check",action=action,job=job,params=params or {}))
    def download(job,target,r):
        p=Path(target)
        if p.is_file() and not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==r["sha256"]:
            return
        digest=hashlib.sha256()
        tmp=None
        try:
            with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
                tmp=Path(f.name)
                while True:
                    chunk=call("image",job,dict(offset=f.tell(),large=True))
                    data=base64.b64decode(chunk["data"],validate=True)
                    if not data:raise ValueError("Incomplete screenshot")
                    digest.update(data)
                    f.write(data)
                    if f.tell()>=chunk["bytes"]:break
            if digest.hexdigest()!=r["sha256"]:
                raise ValueError("Screenshot changed")
            os.replace(tmp,p)
        finally:
            if tmp:tmp.unlink(missing_ok=True)
    def wait(action,job,options):
        print("web status "+job,file=sys.stderr,flush=True)
        result=call(action,job,options)
        until=time.monotonic()+74
        delay=1.2 if action=="check" else .25
        while result["state"]=="running" and time.monotonic()<until:
            time.sleep(delay)
            result=call("status",job)
            delay=min(3,delay*1.6)
        return result
    match args:
        case ["repair",prefix,source,shot]:
            spec=read(source)
            choices=spec["candidates"]
            if not re.fullmatch(r"[a-zA-Z0-9_-]{1,55}",prefix) or not isinstance(choices,list) or not 1<=len(choices)<=2:
                raise ValueError("web repair PREFIX @repair.json shot.png requires 1–2 candidates")
            attempts=[]
            for i,files in enumerate(choices,1):
                if i>1 and files==choices[0]:
                    attempts[-1]["stalled"]="Duplicate candidate skipped. Change the repair method."
                    break
                job=f"{prefix}-try{i}"
                part=wait("trial",job,dict(files=files,check=spec["check"]))
                report=part.get("result") or {}
                attempts.append(dict(job=job,state=part["state"],error=report.get("error"),issues=report.get("issues",[])[:5],
                                     diagnosis=report.get("diagnosis"),restored=report.get("restored"),conflicts=report.get("conflicts",[])))
                if part["state"]!="done":break
                if report.get("ok") and report.get("verified"):
                    download(job,shot,report)
                    print(json.dumps(dict(ok=True,attempts=attempts,result=report),ensure_ascii=False))
                    return
                if not report.get("restored") or not report.get("issues"):break
            print(json.dumps(dict(ok=False,attempts=attempts,reason="Inspect last job and file hashes before further edits"),ensure_ascii=False))
            raise SystemExit(1)
        case ["publish-model",prefix,source,shot]:
            spec=read(source)
            if not re.fullmatch(r"[a-zA-Z0-9_-]{1,55}",prefix) or not isinstance(spec,dict):
                raise ValueError("web publish-model PREFIX @delivery.json shot.png")
            asset=spec["file"]
            if "asset" not in asset or "text" in asset or not call("overview").get("blender") or not asset["path"].lower().endswith(".glb"):
                raise ValueError("Requires Web + Blender task and GLB destination")
            link=dict(path=asset["path"],asset=asset["sha256"],blend=spec["blend"],src=spec["src"])
            scenario=spec["check"]
            if not isinstance(scenario,dict) or not any(i.get("op")=="scene" and i.get("object") and not i.get("absent") for i in scenario.get("steps",[])):
                raise ValueError("Add a scene step checking a named object on the target canvas")
            for op,options in [("apply",dict(files=[asset])),("link",link)]:
                part=wait(op,prefix+"-"+op,options)
                if part["state"]!="done":
                    print(json.dumps(part,ensure_ascii=False))
                    raise SystemExit(1)
            return cli(["check",prefix+"-view",json.dumps(scenario),shot],run,send,read)
        case ["matrix",prefix,source,*rest]:
            if not re.fullmatch(r"[a-zA-Z0-9_-]{1,55}",prefix) or len(rest)>1:
                raise ValueError("web matrix PREFIX @scenario.json [folder]")
            spec=read(source)
            sizes=spec.pop("sizes",[[360,640],[390,844],[430,932],[1440,900]])
            if not isinstance(sizes,list) or not 1<=len(sizes)<=12 or not all(
                    isinstance(v,list) and len(v)==2 and all(type(n)==int and 240<=n<=2400 for n in v) for v in sizes
            ) or len(set(map(tuple,sizes)))!=len(sizes):
                raise ValueError("Expected 1–12 distinct [width,height] pairs, 240–2400 px")
            if rest:Path(rest[0]).mkdir(parents=True,exist_ok=True)
            rows=[]
            stamps=set()
            for width,height in sizes:
                job=f"{prefix}-{width}x{height}"
                reply=wait("check",job,dict(spec,width=width,height=height))
                r=reply.get("result") or {}
                row=dict(job=job,state=reply["state"],ok=r.get("ok") is True)
                rows.append(row)
                if reply["state"]!="done":
                    row["error"]=r.get("error","Check web status before resuming")
                    break
                stamps.add(r.get("source_stamp"))
                if r.get("issues"):row["issues"]=r["issues"][:5]
                if r.get("initialRetry"):row["retry"]=r["initialRetry"]["reason"]
                if rest and r.get("sha256"):
                    row["image"]=str(Path(rest[0])/(job+".png"))
                    download(job,row["image"],r)
            ok=len(rows)==len(sizes) and all(x["ok"] for x in rows) and len(stamps)==1 and None not in stamps
            result=dict(checks=rows,ok=ok)
            if ok:result.update(web_checks=[x["job"] for x in rows],review_stage="Web")
            print(json.dumps(result,ensure_ascii=False))
            if not ok:raise SystemExit(1)
            return
        case ["overview"|"history" as action]:
            result=call(action)
        case ["read"|"glb"|"hash" as action,name]:
            result=call(action,params=dict(path=name))
        case ["replay",new,old,*rest]:
            if len(rest)>2:raise ValueError("web replay NEW OLD [shot.png] [BUILD_ID]")
            spec=call("scenario",params=dict(job=old))
            if len(rest)==2:spec["build"]=rest.pop()
            return cli(["check",new,json.dumps(spec),*rest],run,send,read)
        case ["exec"|"deps"|"run"|"server"|"apply"|"link"|"build"|"check"|"restore"|"status" as action,job,*rest]:
            options={} if action=="status" else dict(job=rest.pop(0)) if action=="restore" else read(rest.pop(0)) if rest else {}
            if len(rest)>1:raise ValueError("See WEB.md")
            result=wait(action,job,options)
            if rest and result["state"]=="done" and "sha256" in result["result"]:
                download(job,rest[0],result["result"])
        case _:
            raise ValueError("web overview | history | matrix PREFIX @scenario.json [folder] | read/hash/glb PATH | exec JOB @command.json | deps JOB @packages.json | run JOB @script.json | server JOB [@action.json] | apply JOB @batch.json | link JOB @export.json | restore JOB OLD_JOB | check JOB @scenario.json [shot.png] | status JOB [shot.png]")
    print(json.dumps(result,ensure_ascii=False))
    if isinstance(result,list):return
    if result.get("state") in ("unknown","error","running") or (result.get("result") or {}).get("ok") is False or (result.get("result") or {}).get("conflicts"):
        raise SystemExit(1)

"""Babylon safeguards and durable job protocol."""
import base64
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import secrets
import shutil
import time
import zlib

SLOW = set("run_agent_script get_screenshot import_asset instantiate_mesh_asset play_scene reload_asset save_scene execute_batch delete_node create_script write_script attach_script".split())


class Refused(ValueError):
    pass


def unpack(result):
    if not result.get("isError"):
        try:
            return json.loads(result["content"][0]["text"])
        except (KeyError,TypeError,IndexError,ValueError):
            pass
    raise Refused("Editor preflight failed. Inspect the active scene.")


def unique_node(tree,args):
    key="id" if args.get("nodeId") else "name"
    value=args.get("nodeId" if key=="id" else "nodeName")
    if not isinstance(value,str) or not value.strip() or not isinstance(tree,list):
        raise Refused("Expected a node ID or name and a complete hierarchy.")
    nodes,stack=[],list(tree)
    while stack:
        item=stack.pop()
        if not isinstance(item,dict) or not isinstance(item.get("children"),list):
            raise Refused("Incomplete hierarchy. No deletion.")
        nodes.append(item)
        stack.extend(item["children"])
    matches=[n for n in nodes if n.get(key)==value]
    if len(matches)!=1:
        choices=[(str(n.get("name"))[:80],str(n.get("id"))[:80],len(n["children"])) for n in matches[:8]]
        raise Refused(f"No deletion. {len(matches)} matches (name, id, children): {choices}. Inspect and use a unique nodeId.")
    node=matches[0]
    uid=node.get("id")
    if not uid or sum(n.get("id")==uid for n in nodes)!=1 or (args.get("nodeName") and node.get("name")!=args["nodeName"]):
        raise Refused("Ambiguous ID or changed name. No deletion.")
    if node["children"] and key=="name":
        raise Refused(f"Subtree with {len(node['children'])} children. Inspect first, then use nodeId {uid}.")
    return {"nodeId":uid}


def import_asset(call,args):
    args=dict(args)
    project=args.pop("bridgeProject",None)
    source=args.get("sourcePath","")
    if not isinstance(source,str) or not source:
        raise Refused("Supply sourcePath.")
    win=PureWindowsPath(source)
    if not project:
        if win.drive:
            raise Refused("Use babylon import SOURCE.glb --project PROJECT_DIR or project-relative sourcePath.")
        if ".." in win.parts:
            raise Refused("Use a project-relative file without parent traversal.")
        args["sourcePath"]=source.replace("\\","/")
        return call("import_asset",args)
    if not all(isinstance(v,str) and Path(v).is_absolute() and not v.startswith(("\\\\","//")) for v in (project,source)):
        raise Refused("Expected absolute local editor-PC paths.")
    root=Path(project).resolve()
    src=Path(source)
    if not (root/"project.bjseditor").is_file() or src.suffix.lower()!=".glb" or not src.is_file() or src.is_symlink():
        raise Refused("Check project.bjseditor and source GLB on the editor PC.")
    scene=unpack(call("get_active_scene",{}))
    path=scene.get("path") if isinstance(scene,dict) else None
    if not path or PureWindowsPath(path).anchor or ".." in PureWindowsPath(path).parts or not (root/path).resolve().is_relative_to(root) or not (root/path).exists():
        raise Refused("Active scene does not match project. Verify its root.")
    temp=root/("bridge-"+secrets.token_hex(16)+".glb")
    with src.open("rb") as f:
        header=f.read(12)
        if header[:8]!=b"glTF\x02\x00\x00\x00" or int.from_bytes(header[8:],"little")!=os.fstat(f.fileno()).st_size:
            raise Refused("Incomplete GLB v2. Finish export before import.")
        out=temp.open("xb")
        try:
            with out:
                out.write(header)
                shutil.copyfileobj(f,out,1024*1024)
            if temp.stat().st_size!=int.from_bytes(header[8:],"little"):
                raise Refused("Source changed during staging.")
            args.update(sourcePath=temp.name,name=args.get("name") or src.name)
            return call("import_asset",args)
        finally:
            temp.unlink(missing_ok=True)


def guarded(request,params):
    name=params.get("name")
    args=params.get("arguments",{})
    def call(tool,arguments):
        return request("tools/call",dict(name=tool,arguments=arguments))
    if name=="delete_node":
        return call(name,unique_node(unpack(call("get_scene_hierarchy",{})),args))
    if name=="import_asset":
        return import_asset(call,args)
    if name=="execute_batch" and re.search(r'"(?:delete_node|import_asset|execute_batch)"',json.dumps(args)):
        raise Refused("Run deletes and imports individually for live preflight.")
    return request("tools/call",params)


def save_image(root,result):
    import exchange
    if result.get("isError"):
        return result
    item=next((x for x in result.get("content",[]) if x.get("type")=="image"),{})
    blob=base64.b64decode(item.get("data",""),validate=True)
    if not blob.startswith(b"\x89PNG\r\n\x1a\n") or blob[12:16]!=b"IHDR" or not blob.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82"):
        raise Refused("Incomplete PNG. Keep preview visible and capture again.")
    offset=8
    while offset<len(blob):
        end=offset+8+int.from_bytes(blob[offset:offset+4],"big")
        if end+4>len(blob) or zlib.crc32(blob[offset+4:end])!=int.from_bytes(blob[end:end+4],"big"):
            raise Refused("Corrupt PNG. Capture again.")
        offset=end+4
    digest=hashlib.sha256(blob).hexdigest()
    exchange.prepare(root)
    name="renders/bjs-"+secrets.token_hex(10)+".png"
    path=exchange.exchange_path(root,name)
    tmp=path.with_suffix(".partial~")
    f=tmp.open("xb")
    try:
        with f:
            f.write(blob)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    return {"structuredContent":{"file":name,"sha256":digest,"bytes":len(blob),
            "width":int.from_bytes(blob[16:20],"big"),"height":int.from_bytes(blob[20:24],"big")}}


def cli(base,token,run,cmd,args,redirect,read,show,option):
    import work
    import exchange
    import sys
    def ask(**q):
        return work.request(base,token,dict(q,run=run),redirect)
    wait=float(option(args,"--wait","8"))
    if not 0<=wait<=360:
        raise ValueError("Use --wait 0..360")
    fresh="--fresh" in args
    if fresh:
        args.remove("--fresh")
    job=option(args,"--job","")
    if cmd=="call":
        if not 1<=len(args)<=2:
            raise ValueError("call babylon.tool @args.json [--job ID] [--wait seconds]")
        tool=args[0]
        params=read(args[1]) if len(args)==2 else {}
    elif args[:1]==["result"] and len(args)==2:
        job=args[1]
        tool=None
    elif args[:1]==["sheet"] and 3<=len(args)<=14:
        frames=[]
        hashes={}
        for identifier in args[2:]:
            info=ask(op="result",id=identifier)
            if info.get("tool")!="babylon.get_screenshot" or info.get("status")!="returned":
                raise ValueError(f"Capture {identifier}: {info.get('status')}. Check babylon result first.")
            data=(info.get("result") or {}).get("structuredContent") or {}
            if not re.fullmatch(r"renders/bjs-[0-9a-f]{20}\.png",data.get("file","")):
                raise ValueError("Missing durable image")
            if data["sha256"] in hashes:
                print("Identical pixels: "+hashes[data["sha256"]]+" / "+identifier,file=sys.stderr)
            hashes[data["sha256"]]=identifier
            frames.append(data["file"])
        return exchange.resilient_transfer(base,token,["review",args[1],*frames],redirect)
    elif args==["jobs"]:
        print(json.dumps(ask(op="jobs"),ensure_ascii=False))
        return
    elif args[:1]==["import"]:
        root=option(args,"--project")
        folder=option(args,"--folder","")
        if len(args)!=2:
            raise ValueError("babylon import SOURCE.glb --project EDITOR_PROJECT_DIR [--folder SUBDIR]")
        tool="babylon.import_asset"
        params=dict(sourcePath=args[1],folder=folder)
        if root:
            params["bridgeProject"]=root
    elif args[:1] in (["capture"],["preview"]):
        size=option(args,"--size","960x540")
        if len(args)!=1 or not re.fullmatch(r"\d{2,4}x\d{2,4}",size):
            raise ValueError("babylon capture --size 960x540")
        w,h=map(int,size.split("x"))
        if not (64<=w<=4096 and 64<=h<=4096 and w*h<=8294400):
            raise ValueError("Use 64..4096 pixels per side and at most 4K total")
        tool="babylon.get_screenshot"
        params=dict(width=w,height=h)
    else:
        raise ValueError("babylon capture | import | jobs | result ID")
    if tool:
        if not isinstance(params,dict):
            raise ValueError("Babylon arguments must be an object.")
        if not job:
            job="bjs-"+secrets.token_hex(10)
        print("Recovery: python mcp.py babylon result "+job,file=sys.stderr,flush=True)
        accepted=ask(op="submit",id=job,tool=tool,args=params,fresh=fresh)
        job=accepted["id"]
        if accepted.get("existing"):
            print("Reused earlier job "+job+". Verify state before --fresh with a new ID.",file=sys.stderr)
    deadline=time.monotonic()+wait
    while True:
        info=ask(op="result",id=job)
        status=info["status"]
        if status not in ("accepted","running"):
            break
        if time.monotonic()>=deadline:
            print(json.dumps(dict(id=job,status=status,next="python mcp.py babylon result "+job,
                note="Pending, not complete. Continue independent work. Do not repeat.")))
            return
        time.sleep(min(1,max(0,deadline-time.monotonic())))
    result=info.get("result") or {}
    if status=="unknown":
        raise ValueError(f"{job}: outcome unknown. Inspect editor, jobs and handoff before retry.")
    if info["tool"]=="babylon.get_screenshot" and status=="returned":
        data=result.get("structuredContent") or {}
        name=data.get("file","")
        if not re.fullmatch(r"renders/bjs-[0-9a-f]{20}\.png",name):
            raise ValueError("Missing durable screenshot. Check bridge version and preview.")
        dest=Path("looks")/Path(name).name
        dest.parent.mkdir(exist_ok=True)
        exchange.resilient_transfer(base,token,["get",name,str(dest)],redirect)
        if exchange.digest(dest)!=data.get("sha256"):
            raise ValueError("Screenshot checksum mismatch. Download job result again.")
        print(json.dumps(dict(data,local=str(dest.resolve()),id=job),ensure_ascii=False))
    elif not show(result) or status=="failed":
        raise ValueError(f"Check job {job} before retrying.")

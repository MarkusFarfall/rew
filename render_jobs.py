"""Generate Blender-side background jobs. No Blender dependency in the bridge."""
import json
import re
import time
from pathlib import Path

JOB = re.compile(r"job-[0-9a-f]{16}")

WORKER = r'''
import bpy, json, os, time
from pathlib import Path
folder = Path(folder)
def publish(state):
    job.update(state=state, updated=time.time())
    tmp = folder / (job["id"]+".tmp")
    tmp.write_text(json.dumps(job), encoding="utf8")
    os.replace(tmp,folder/(job["id"]+".json"))
try:
    scene=bpy.data.scenes[job["scene"]]
    scene.render.image_settings.file_format="PNG"
    scene.render.use_file_extension=True
    scene.render.use_multiview=False
    # Do not write the source scene's compositor File Output destinations.
    tree=getattr(scene,"compositing_node_group",None) or getattr(scene,"node_tree",None)
    def mute_outputs(tree,visited):
        if not tree or tree in visited:return
        visited.add(tree)
        for node in tree.nodes:
            if node.type=="OUTPUT_FILE":node.mute=True
            if node.type=="GROUP":mute_outputs(node.node_tree,visited)
    mute_outputs(tree,set())
    for n,camera in enumerate(job["cameras"],1):
        scene.camera=scene.objects[camera]
        name=job["id"]+"-"+str(n).zfill(2)+".png"
        dest=folder/name
        if dest.exists():raise ValueError("Destination already exists")
        scene.render.filepath=str(dest)
        job["current"]=camera
        publish("running")
        result=bpy.ops.render.render(write_still=True,scene=scene.name)
        if "FINISHED" not in result or not dest.is_file() or not dest.stat().st_size:
            raise RuntimeError("Image not written")
        job["files"].append("renders/"+name)
    job["current"]=""
    publish("done")
except Exception as exc:
    job["error"]=str(exc)[:300]
    publish("error")
    raise
'''

LAUNCH = r'''
import bpy, json, subprocess, os, time
from pathlib import Path
base=Path(base)
for d in (base,base/"renders",base/"exports"):
    if not d.is_dir() or d.resolve()!=d.absolute():raise ValueError("Invalid exchange folder")
scene=bpy.context.scene
cameras=list(dict.fromkeys(cameras))
if render:
    if not cameras and scene.camera:cameras=[scene.camera.name]
    if not cameras or len(cameras)>24 or any(not scene.objects.get(c) or scene.objects[c].type!="CAMERA" for c in cameras):
        raise ValueError("Choose 1-24 scene cameras: "+str([o.name for o in scene.objects if o.type=="CAMERA"][:24]))
snapshot=base/"exports"/(label+".blend")
if snapshot.exists() or snapshot.is_symlink():raise ValueError("Checkpoint occupied")
if "FINISHED" not in bpy.ops.wm.save_as_mainfile(filepath=str(snapshot),copy=True,relative_remap=True,check_existing=False):
    raise RuntimeError("Snapshot failed")
job=dict(id=label,scene=scene.name,cameras=cameras,total=len(cameras),files=[],snapshot="exports/"+snapshot.name,updated=time.time())
if render:
    folder=base/"renders"
    status=folder/(label+".json")
    if status.exists() or status.is_symlink():raise ValueError("Status occupied")
    job["state"]="queued"
    status.write_text(json.dumps(job),encoding="utf8")
    script="job="+repr(job)+"\nfolder="+repr(str(folder))+"\n"+worker
    try:
        with (folder/(label+".log")).open("xb") as log:
            subprocess.Popen([bpy.app.binary_path,"--background","--factory-startup","--disable-autoexec",
                str(snapshot),"--python-exit-code","1","--python-expr",script],
                stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except Exception:
        job.update(state="error",error="Launch failed")
        status.write_text(json.dumps(job),encoding="utf8")
        raise
print(json.dumps(job))
'''


def command(base,label,cameras,render):
    if not JOB.fullmatch(label) or len(cameras)>24:
        raise ValueError("Expected job id and up to 24 cameras")
    values=dict(base=str(base),label=label,cameras=cameras,render=render,worker=WORKER)
    return f"exec({LAUNCH!r},{values!r})"


def recent(root):
    folder = Path(root)/"renders"
    jobs=[]
    try:
        if folder.resolve()!=folder.absolute():return []
        paths=[p for p in folder.glob("job-*.json") if JOB.fullmatch(p.stem) and not p.is_symlink() and p.is_file()]
        for path in sorted(paths,key=lambda p:p.stat().st_mtime,reverse=True)[:5]:
            try:
                if path.stat().st_nlink!=1 or path.stat().st_size>65536:continue
                job=json.loads(path.read_text("utf8"))
                if not isinstance(job,dict) or job.get("id")!=path.stem:continue
                state=job.get("state")
                if state not in ("running","queued","done","error"):continue
                age=int(time.time()-path.stat().st_mtime)
                if age>3600 and state in ("done","error"):continue
                if state in ("queued","running") and age>600:state="stale"
                total=job.get("total")
                if type(total)!=int or not 1<=total<=24 or not isinstance(job.get("files"),list):continue
                jobs.append(dict(id=path.stem,state=state,total=total,done=min(total,len(job["files"])),camera=str(job.get("current") or "")[:80]))
            except (OSError,ValueError):continue
    except OSError:pass
    return jobs

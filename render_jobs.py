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
    # Only the disposable background process changes settings.
    match=job.get("camera_match")
    if match:
        # This process owns the disposable copy. Never add cameras to the live scene.
        from mathutils import Matrix
        if job["quality"] not in ("workbench","preview") or job["total"]!=1:
            raise ValueError("Camera matching is for one preview")
        lens=bpy.data.cameras.new("Studio reference")
        lens.type="PERSP"
        lens.sensor_fit="HORIZONTAL"
        lens.sensor_width=36
        lens.lens=match["lens_mm"]
        lens.clip_start,lens.clip_end=match["clip"]
        fitted=bpy.data.objects.new("Studio reference",lens)
        scene.collection.objects.link(fitted)
        fitted.matrix_world=Matrix(match["matrix"])
        for marker in scene.timeline_markers:
            if marker.camera:marker.camera=None
        r=scene.render
        r.use_border=False
        r.pixel_aspect_x=r.pixel_aspect_y=1
        r.resolution_x,r.resolution_y=match["size"]
        r.resolution_percentage=100
    if job.get("quality")=="workbench":
        scene.render.engine="BLENDER_WORKBENCH"
        scene.display.shading.light="STUDIO"
        scene.display.shading.color_type="MATERIAL"
        scene.display.shading.show_cavity=True
        scene.display.shading.show_xray=False
        scene.display.render_aa="FXAA"
    if job.get("quality") in ("preview","workbench"):
        r=scene.render
        limit=960
        scale=min(r.resolution_percentage/100,limit/max(r.resolution_x,r.resolution_y))
        r.resolution_x=max(4,int(r.resolution_x*scale))
        r.resolution_y=max(4,int(r.resolution_y*scale))
        r.resolution_percentage=100
        if hasattr(r,"use_motion_blur"):r.use_motion_blur=False
        if hasattr(r,"use_compositing"):r.use_compositing=False
        if hasattr(r,"use_sequencer"):r.use_sequencer=False
        if hasattr(scene,"cycles"):
            scene.cycles.samples=min(12,scene.cycles.samples)
            scene.cycles.max_bounces=min(4,scene.cycles.max_bounces)
            for layer in scene.view_layers:
                if getattr(layer,"samples",0)>12:layer.samples=12
        if hasattr(scene,"eevee") and hasattr(scene.eevee,"taa_render_samples"):
            scene.eevee.taa_render_samples=min(12,scene.eevee.taa_render_samples)
    job["resolution"]=[int(v*scene.render.resolution_percentage/100) for v in (scene.render.resolution_x,scene.render.resolution_y)]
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
    if hasattr(scene.render,"use_persistent_data"):scene.render.use_persistent_data=False
    if job.get("retry") and job.get("oom") and job["quality"]=="preview" and scene.render.engine=="CYCLES":
        scene.cycles.device="CPU"
    for n,camera in enumerate(job["cameras"],1):
        if n<=len(job["files"]):continue
        scene.camera=fitted if match else scene.objects[camera]
        name=job["id"]+"-"+str(n).zfill(2)+".png"
        dest=folder/name
        if dest.exists():raise ValueError("Destination already exists")
        scene.render.filepath=str(dest)
        job["current"]=camera
        publish("running")
        if dest.is_symlink():raise ValueError("Unsafe output")
        result=bpy.ops.render.render(write_still=True,scene=scene.name)
        if "FINISHED" not in result or not dest.is_file() or not dest.stat().st_size:
            raise RuntimeError("Image not written")
        job["files"].append("renders/"+name)
        job.setdefault("stamps",[]).append([dest.stat().st_size,dest.stat().st_mtime_ns])
        publish("running")
    job["current"]=""
    publish("done")
except Exception as exc:
    job["error"]=str(exc)[:300]
    job["oom"]="out of memory" in str(exc).lower()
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
if camera_match:
    cameras=["Studio reference"]
elif render:
    if not cameras and scene.camera:cameras=[scene.camera.name]
    if not cameras or len(cameras)>24 or any(not scene.objects.get(c) or scene.objects[c].type!="CAMERA" for c in cameras):
        raise ValueError("Choose 1-24 scene cameras: "+str([o.name for o in scene.objects if o.type=="CAMERA"][:24]))
snapshot=base/"exports"/(label+".blend")
if snapshot.exists() or snapshot.is_symlink():raise ValueError("Checkpoint occupied")
if "FINISHED" not in bpy.ops.wm.save_as_mainfile(filepath=str(snapshot),copy=True,relative_remap=True,check_existing=False):
    raise RuntimeError("Snapshot failed")
job=dict(id=label,quality=quality,scene=scene.name,cameras=cameras,total=len(cameras),files=[],snapshot="exports/"+snapshot.name,updated=time.time())
if camera_match:job["camera_match"]=camera_match
if render:
    folder=base/"renders"
    status=folder/(label+".json")
    if status.exists() or status.is_symlink():raise ValueError("Status occupied")
    job["snapshot_stamp"]=[snapshot.stat().st_size,snapshot.stat().st_mtime_ns]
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


RETRY = r'''
import bpy,os,json,subprocess,time
from pathlib import Path
base=Path(base)
folder=base/"renders"
snapshot=base/"exports"/(label+".blend")
status=folder/(label+".json")
if any(p.resolve()!=p.absolute() or not p.is_file() for p in (status,snapshot)) or status.stat().st_size>65536:
    raise ValueError("Invalid job paths")
job=json.loads(status.read_text("utf8"))
def stamp(p):
    if p.is_symlink() or not p.is_file() or p.stat().st_size<=0:raise ValueError("Job file missing")
    return [p.stat().st_size,p.stat().st_mtime_ns]
if (job.get("id")!=label or job.get("state")!="error" or job.get("retry") or
    job.get("snapshot")!="exports/"+snapshot.name or job.get("snapshot_stamp")!=stamp(snapshot)
    or job.get("quality") not in ("workbench","preview","final")):
    raise ValueError("Only a failed, unchanged 12.19+ job can resume once")
cameras=job["cameras"]
files=job["files"]
if not isinstance(cameras,list) or not len(files)<len(cameras)<=24 or job["total"]!=len(cameras):
    raise ValueError("Bad job manifest")
expected=[f"renders/{label}-{i+1:02d}.png" for i in range(len(cameras))]
if files!=expected[:len(files)] or [stamp(base/n) for n in files]!=job.get("stamps",[]):
    raise ValueError("Existing frames changed")
if any((base/n).exists() or (base/n).is_symlink() for n in expected[len(files):]):
    raise ValueError("Unexpected output, inspect manually")
job.update(retry=True,state="queued",updated=time.time())
job.pop("error",None)
script="job="+repr(job)+"\nfolder="+repr(str(folder))+"\n"+worker
with (folder/(label+"-retry.log")).open("xb") as log:
    tmp=folder/(label+"-retry.tmp")
    with tmp.open("x",encoding="utf8") as f:json.dump(job,f)
    os.replace(tmp,status)
    try:
        subprocess.Popen([bpy.app.binary_path,"--background","--factory-startup","--disable-autoexec",
            str(snapshot),"--python-exit-code","1","--python-expr",script],
            stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except Exception:
        job.update(state="error",error="Resume launch failed")
        status.write_text(json.dumps(job),encoding="utf8")
        raise
print(json.dumps(job))
'''

def retry_command(base,label):
    if not JOB.fullmatch(label):raise ValueError("Expected job ID")
    values=dict(base=str(base),label=label,worker=WORKER)
    return f"exec({RETRY!r},{values!r})"

def quality_mode(args,proof=False):
    shade=proof and "--shading" in args
    if shade:
        args.remove("--shading")
        if "--final" in args or "--overview" in args:
            raise ValueError("Use --shading alone for 1-2 affected views")
    flags=[flag for flag in ("--overview","--final") if flag in args]
    if len(flags)>1:
        raise ValueError("Use --overview for multi-view previews OR --final for requested deliverables")
    if flags:
        args.remove(flags[0])
    if not flags and len(args)>2:
        raise ValueError("Local preview: choose 1-2 affected cameras. Use --overview for necessary extra preview angles or --final only for requested delivery.")
    if "--final" in flags:
        return "final"
    return "workbench" if proof and not shade else "preview"


def command(base,label,cameras,render,quality="preview",camera_match=None):
    if camera_match is not None and (not render or cameras or quality not in ("workbench","preview")):
        raise ValueError("Use camera matching for a single preview without named cameras")
    if not JOB.fullmatch(label) or len(cameras)>24:
        raise ValueError("Expected job id and up to 24 cameras")
    values=dict(camera_match=camera_match,quality=quality,base=str(base),label=label,cameras=cameras,render=render,worker=WORKER)
    return f"exec({LAUNCH!r},{values!r})"


def recent(root, labels=None, *, overview=False, previews=False):
    folder = Path(root)/"renders"
    jobs=[]
    try:
        if folder.resolve()!=folder.absolute():return []
        candidates = folder.glob("job-*.json") if labels is None else (
            folder/(label+".json") for label in labels if isinstance(label,str) and JOB.fullmatch(label))
        paths=[p for p in candidates if JOB.fullmatch(p.stem) and not p.is_symlink() and p.is_file()]
        for path in sorted(paths,key=lambda p:p.stat().st_mtime,reverse=True)[:60]:
            try:
                if path.stat().st_nlink!=1 or path.stat().st_size>65536:continue
                job=json.loads(path.read_text("utf8"))
                if not isinstance(job,dict) or job.get("id")!=path.stem:continue
                state=job.get("state")
                if state not in ("running","queued","done","error"):continue
                age=int(time.time()-path.stat().st_mtime)
                if not overview and labels is None and age>3600 and state in ("done","error"):continue
                if overview and ((state=="done" and age>=15) or (state=="error" and age>=120)
                        or (state in ("queued","running") and age>=720)):
                    continue
                if state in ("queued","running") and age>600:state="stale"
                total=job.get("total")
                if type(total)!=int or not 1<=total<=24 or not isinstance(job.get("files"),list):continue
                files=job["files"]
                if len(files)>total or (state=="done" and len(files)!=total) or (labels is not None and files!=[f"renders/{path.stem}-{n:02d}.png" for n in range(1,len(files)+1)]):
                    continue
                if previews:
                    if state=="done" and job.get("quality") in ("workbench","preview") and job.get("snapshot")=="exports/"+path.stem+".blend":
                        jobs.extend(files)
                    continue
                jobs.append(dict(id=path.stem,state=state,total=total,done=len(files),age=max(0,age),
                                 camera=str(job.get("current") or "")[:80]))
            except (OSError,ValueError):continue
    except OSError:pass
    if overview:
        jobs.sort(key=lambda j: j["state"]=="done")
        return jobs[:3]
    return jobs if labels is not None else jobs[:5]


def sheets(dest, files, transfer, prefix="review"):
    """Make contact sheets directly in the viewing directory. Always use the returned local path."""
    import contextlib, io, hashlib
    if not 1<=len(files)<=24 or len(set(files))!=len(files):
        raise ValueError("Choose 1-24 distinct exchange images")
    if any(Path(f).suffix.lower() not in (".png",".jpg",".jpeg",".webp") for f in files):
        raise ValueError("Expected image names")
    pages=[]
    for start in range(0,len(files),4):
        group=files[start:start+4]
        path=Path(dest)/f"{prefix}-{start+1:02d}-{start+len(group):02d}.jpg"
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            transfer(["review",str(path),*group])
        result=json.loads(buf.getvalue())
        if [row.get("name") for row in result["frames"]]!=group:
            raise ValueError("Sheet does not match requested frames")
        actual=Path(result["sheet"])
        if result.get("sha256") and hashlib.sha256(actual.read_bytes()).hexdigest()!=result["sha256"]:
            raise ValueError("Local sheet changed")
        pages.append(dict(path=str(actual),first=start+1,last=start+len(group)))
    return pages


def collect(label, dest, transfer, wait=45, originals=False):
    """Poll only the manifest. Never invoke Blender on resume or guess what finished."""
    import contextlib, io
    if not JOB.fullmatch(label) or not 0 <= wait <= 120:
        raise ValueError("Expected job-<16 hex digits> and --wait 0..120")

    def read(cmd):
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            transfer(cmd)
        return json.loads(buf.getvalue())

    deadline = time.monotonic() + wait
    delay = 2
    while True:
        view = read(["view", "renders/"+label+".json"])
        if view.get("truncated"):
            raise ValueError("Job manifest too large")
        job = json.loads(view["text"])
        if not isinstance(job,dict) or job.get("id") != label:
            raise ValueError("Job ID mismatch")
        state, total, files = job.get("state"), job.get("total"), job.get("files")
        if (state not in ("done","error","running","queued") or type(total)!=int or not 1<=total<=24
                or not isinstance(files,list) or len(files)>total
                or files != [f"renders/{label}-{n:02d}.png" for n in range(1,len(files)+1)]
                or (state=="done" and len(files)!=total)):
            raise ValueError("Invalid render manifest. Inspect blender jobs ID.")
        remaining = deadline - time.monotonic()
        if state in ("done","error") or remaining <= 0:
            break
        time.sleep(min(delay,remaining))
        delay=min(8,delay+2)
    result=dict(job=label,state=state,done=len(files),total=total,files=files,sheets=[])
    if state != "done":
        result["action"]="Inspect blender jobs ID and the job log. Resume with --job ID. Do not relaunch or submit a partial set."
    if state=="error":
        result["error"]=str(job.get("error",""))[:300]
        if not job.get("retry") and job.get("snapshot_stamp") and len(files)<total:
            result["action"]="After addressing the cause, resume remaining cameras once: blender proof NEW_DIR --job "+label+" --retry"
        else:
            result["action"]="Inspect the job log. Preserve completed frames. Do not repeat the full batch."
    if originals and files:
        transfer(["sync",str(dest),*files])
    if files:
        result["sheets"]=sheets(dest,files,transfer,label)
    return result

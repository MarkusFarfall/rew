"""Single cheap diagnostic view with a reproducible camera and no saved scene changes."""
import json, math, re
from pathlib import Path

SCRIPT = r"""
def studio_detail():
    import bpy, math, json
    from pathlib import Path
    from mathutils import Vector,Quaternion
    s=bpy.context.scene
    if bpy.app.is_job_running("RENDER") or bpy.context.mode!="OBJECT":
        raise RuntimeError("Editor busy or not in Object mode")
    obj=s.objects.get(NAME)
    if obj is None or obj.type not in ("MESH","CURVE","SURFACE","FONT"):
        raise ValueError("Use an exact visible geometry object name")
    path=Path(ROOT)/"renders"/LEAF
    path.parent.mkdir(exist_ok=True)
    if path.parent.resolve()!=path.parent or path.exists() or path.is_symlink():raise ValueError("Unsafe output")
    target=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    bounds=[target.matrix_world@Vector(v) for v in target.bound_box]
    center=sum(bounds,Vector())/8
    radius=max((p-center).length for p in bounds)
    if radius<1e-8:raise ValueError("Empty bounds")
    if POSE is None:
        az,el=map(math.radians,(AZ,EL))
        direction=Vector((math.sin(az)*math.cos(el),-math.cos(az)*math.cos(el),math.sin(el)))
        rotation=(-direction).to_track_quat("-Z","Y")
        pose=[*center,*rotation,radius,ZOOM]
    else:
        pose=POSE
        center=Vector(pose[:3])
        rotation=Quaternion(pose[3:7]).normalized()
        radius,zoom=pose[7:]
        direction=rotation@Vector((0,0,1))
    scene=cam=data=None
    try:
        scene=s.copy()
        # Shallow scene copies share collections. Link the camera only to the new master collection.
        scene.use_nodes=False
        r=scene.render
        r.engine="BLENDER_WORKBENCH"
        r.use_compositing=r.use_sequencer=r.use_border=r.use_multiview=False
        r.resolution_x=r.resolution_y=768
        r.pixel_aspect_x=r.pixel_aspect_y=1
        r.resolution_percentage=100
        r.image_settings.file_format="PNG"
        r.image_settings.color_mode="RGB"
        r.filepath=str(path)
        for marker in scene.timeline_markers:marker.camera=None
        sh=scene.display.shading
        sh.light="STUDIO"
        sh.color_type="MATERIAL"
        sh.show_cavity=True
        sh.show_xray=XRAY
        data=bpy.data.cameras.new("QA")
        data.type="ORTHO"
        data.ortho_scale=2.5*radius/pose[8]
        data.clip_start=max(.00001,radius*.001)
        data.clip_end=max(1,radius*100)
        cam=bpy.data.objects.new("QA",data)
        scene.collection.objects.link(cam)
        cam.location=center+direction*radius*5
        cam.rotation_euler=rotation.to_euler()
        scene.camera=cam
        bpy.ops.render.render(scene=scene.name,write_still=True)
        if not path.is_file():raise RuntimeError("No preview written")
        print("DETAIL_POSE="+json.dumps(pose))
    finally:
        if scene:bpy.data.scenes.remove(scene)
        if cam:bpy.data.objects.remove(cam,do_unlink=True)
        if data and not data.users:bpy.data.cameras.remove(data)
studio_detail()
"""

def capture(args,root,leaf,execute,download,task):
    usage="blender closeup NEW.png OBJECT [AZ EL ZOOM | --match PREVIOUS.png] [--xray]"
    args=list(args)
    xray=args[-1:]==["--xray"]
    if xray:args.pop()
    if len(args) not in (2,4,5):raise ValueError(usage)
    out=Path(args[0])
    meta=Path(str(out)+".view.json")
    if out.suffix.lower()!=".png" or out.exists() or meta.exists() or out.is_symlink() or meta.is_symlink():raise ValueError(usage)
    az,el,zoom=35,15,1
    pose=None
    if len(args)==4:
        if args[2]!="--match":raise ValueError(usage)
        old=json.loads(Path(args[3]+".view.json").read_text("utf8"))
        if old["task"]!=task:raise ValueError("Wrong task")
        pose=old["pose"]
        if len(pose)!=9 or not all(type(n) in (float,int) and math.isfinite(n) for n in pose) or pose[7]<=0 or not .1<=pose[8]<=10:raise ValueError(usage)
    elif len(args)==5:
        az,el,zoom=map(float,args[2:])
        if not math.isfinite(az) or not -90<=el<=90 or not .1<=zoom<=10:raise ValueError(usage)
    env=dict(NAME=args[1],ROOT=root,LEAF=leaf,AZ=az,EL=el,ZOOM=zoom,POSE=pose,XRAY=xray)
    response=execute(f"exec({SCRIPT!r},{env!r})")
    found=re.search(r"DETAIL_POSE=(\[[0-9eE+., -]+\])",str(response))
    if not found:raise RuntimeError("Preview failed. Check exact object name, render activity and editor mode.")
    remote="renders/"+leaf
    print(remote,flush=True)
    out.parent.mkdir(parents=True,exist_ok=True)
    download(remote,str(out))
    with meta.open("x",encoding="utf8") as f:
        json.dump(dict(pose=json.loads(found[1]),task=task,source=remote),f)

FRAMING = r"""
import bpy,json,math
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
s=bpy.context.scene
cam=s.objects.get(CAMERA)
slot=s.objects.get(TARGET)
if not cam or cam.type!="CAMERA" or cam.data.type not in {"PERSP","ORTHO"} or not slot:
    raise ValueError("Specify an existing camera and anchor in the active scene")
if bpy.app.is_job_running("RENDER") or getattr(bpy.context.screen,"is_animation_playing",False):
    raise ValueError("Stop playback or wait for rendering")
w,d,h=SIZE
frame,sub=s.frame_current,s.frame_subframe
rows=[]
try:
    for n in FRAMES:
        s.frame_set(n)
        graph=bpy.context.evaluated_depsgraph_get()
        camera=cam.evaluated_get(graph)
        mat=slot.evaluated_get(graph).matrix_world
        corners=[world_to_camera_view(s,camera,mat@Vector((x,y,z))) for x in (-w/2,w/2) for y in (-d/2,d/2) for z in (0,h)]
        border=s.render.use_border
        r=s.render
        l,b,u,t=(r.border_min_x,r.border_min_y,r.border_max_x,r.border_max_y) if border else (0,0,1,1)
        margin=min(min(p.x-l,u-p.x,p.y-b,t-p.y) for p in corners)
        depth=all(camera.data.clip_start<=p.z<=camera.data.clip_end for p in corners)
        rows.append(dict(frame=n,margin=round(margin,4),clipped=margin<0 or not depth,
            height=round(max(p.y for p in corners)-min(p.y for p in corners),4)))
finally:
    s.frame_set(frame,subframe=sub)
print("FRAMING "+json.dumps(dict(samples=rows,lights=sum(o.type=="LIGHT" and not o.hide_render for o in s.objects),
    note="Local bottom-centered box, normalized full-frame margin and height. Sampled frames only. Check occlusion, lighting and contrast visually.")))
"""

def framing(args):
    if len(args)!=6:raise ValueError("blender framing CAMERA ANCHOR WIDTH DEPTH HEIGHT 1,61,121 (anchor-local units)")
    size=list(map(float,args[2:5]))
    frames=list(dict.fromkeys(map(int,args[5].split(","))))
    if not 1<=len(frames)<=24 or not all(-1048574<=n<=1048574 for n in frames) or not all(0<v<=1e6 for v in size):
        raise ValueError("Use 1-24 valid frames and positive dimensions")
    return f"exec({FRAMING!r},{dict(CAMERA=args[0],TARGET=args[1],SIZE=size,FRAMES=frames)!r})"

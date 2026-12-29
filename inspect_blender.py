"""Scripts sent only on explicit CLI requests. Paths belong to the PC."""
CHECKPOINT = """
import bpy, pathlib
target = pathlib.Path(OUTPUT) / "exports" / (LABEL+".blend")
if target.exists():
    raise RuntimeError("Checkpoint exists")
if 'FINISHED' not in bpy.ops.wm.save_as_mainfile(filepath=str(target),copy=True,relative_remap=True):
    raise RuntimeError("Save failed")
print(target, target.stat().st_size)
"""

VIEWS = """
import bpy, pathlib
from mathutils import Vector
from itertools import product

def inspect_views():
    paths = [pathlib.Path(OUTPUT) / "renders" / (LABEL+"_"+suffix+".png")
             for suffix in ("front","side","back","threequarter") + (("top",) if globals().get("TOP") else ())]
    if any(p.exists() for p in paths):
        raise RuntimeError("Output exists")
    sources = [o for o in bpy.context.selected_objects if o.type=="MESH" and o.visible_get()]
    if not sources:
        raise RuntimeError("Select visible mesh objects")
    graph = bpy.context.evaluated_depsgraph_get()
    scene = bpy.data.scenes.new("Bridge inspection")
    objects, meshes = [], []
    camera = None
    try:
        bounds = []
        for obj in sources:
            evaluated = obj.evaluated_get(graph)
            mesh = bpy.data.meshes.new_from_object(evaluated, depsgraph=graph)
            meshes.append(mesh)
            clone = bpy.data.objects.new("Inspection", mesh)
            objects.append(clone)
            scene.collection.objects.link(clone)
            clone.matrix_world = evaluated.matrix_world.copy()
            bounds.extend(evaluated.matrix_world @ Vector(v) for v in evaluated.bound_box)
        low, high = [Vector([fn(v[i] for v in bounds) for i in range(3)]) for fn in (min,max)]
        center = (low+high)*.5
        span = max((high-low).length, .001)
        camera = bpy.data.cameras.new("Inspection")
        cam = bpy.data.objects.new("Inspection",camera)
        objects.append(cam)
        scene.collection.objects.link(cam)
        scene.camera = cam
        camera.type = 'ORTHO'
        camera.ortho_scale = span*1.08
        camera.clip_start = span*.001
        camera.clip_end = span*10
        scene.render.engine = 'BLENDER_WORKBENCH'
        scene.render.resolution_x = scene.render.resolution_y = 640
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = 'PNG'
        scene.display.shading.light = 'STUDIO'
        scene.display.shading.color_type = 'MATERIAL'
        scene.display.shading.show_cavity = True
        for direction,path in zip(((0,-1,0),(1,0,0),(0,1,0),(1,-1,.65),(0,0,1)),paths):
            cam.location = center + Vector(direction).normalized()*span*3
            cam.rotation_euler = (center-cam.location).to_track_quat('-Z','Y').to_euler()
            if direction==(0,0,1):
                cam.rotation_euler=(0,0,0)
            scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True,scene=scene.name)
            print(path, path.stat().st_size)
    finally:
        bpy.data.scenes.remove(scene)
        for obj in objects:
            bpy.data.objects.remove(obj,do_unlink=True)
        for mesh in meshes:
            bpy.data.meshes.remove(mesh)
        if camera:
            bpy.data.cameras.remove(camera)

inspect_views()
"""

# Orthographic geometry inspection. Read evaluated meshes only. No scene or render settings are changed.
DETAIL = r'''
import bpy, json, math, zlib, struct
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree

def inspect_detail():
    ctx=bpy.context
    source=ctx.scene.objects.get(TARGET)
    if not source or not source.visible_get() or source.type not in {"MESH","FONT","CURVE","SURFACE"}:
        raise ValueError("Choose an exact visible geometry name")
    out=Path(OUTPUT)/"renders"
    if not out.is_dir() or out.resolve()!=out.absolute():
        raise ValueError("Invalid exchange folder")
    graph=ctx.evaluated_depsgraph_get()
    def bounds(obj):
        corners=[obj.matrix_world @ Vector(v) for v in obj.bound_box]
        return [Vector([fn(v[k] for v in corners) for k in range(3)]) for fn in (min,max)]
    lo,hi=bounds(source.evaluated_get(graph))
    center=(lo+hi)/2
    extent=hi-lo
    span=extent.length
    if not math.isfinite(span) or span<1e-7:
        raise ValueError("No measurable surface")
    # Small lettering needs a deeper local cut to include raised hardware.
    margin=1.5 if source.type=="FONT" else .23
    nearby=[]
    for obj in ctx.scene.objects:
        if obj.type not in {"MESH","FONT","CURVE","SURFACE"} or obj==source or not obj.visible_get():
            continue
        a,b=bounds(obj.evaluated_get(graph))
        d=Vector([max(0,a[k]-hi[k],lo[k]-b[k]) for k in range(3)]).length
        if d<span*margin: nearby.append((d,(a+b-2*center).length,obj))
    nearby.sort(key=lambda item:(item[0]>span*.01,item[2].type!="FONT",item[0],item[1]))
    vertices=[]; triangles=[]; parts=[]; hits=[]; skipped=[]; colors=[]
    focus=None; crossings=[]
    for dist,_,obj in [(0,0,source)]+nearby[:96]:
        ev=obj.evaluated_get(graph)
        mesh=ev.to_mesh()
        try:
            if not mesh or not mesh.polygons or len(mesh.polygons)>120000 or len(mesh.vertices)>160000:
                if obj==source:raise ValueError("Empty or too dense, choose a smaller part")
                skipped.append(obj.name)
                continue
            mesh.calc_loop_triangles()
            if len(mesh.loop_triangles)+len(triangles)>220000:
                if obj==source:raise ValueError("Choose a smaller part")
                skipped.append(obj.name)
                continue
            matrix=ev.matrix_world.copy()
            points=[matrix@v.co-center for v in mesh.vertices]
            if obj==source:
                # Evaluated curve and text bounds can include padded control cages.
                actual_lo,actual_hi=[Vector([fn(p[k] for p in points) for k in range(3)]) for fn in (min,max)]
                offset=(actual_hi+actual_lo)*.5
                center+=offset
                points=[p-offset for p in points]
                extent=actual_hi-actual_lo
                span=extent.length
                if not math.isfinite(span) or span<1e-7: raise ValueError("No surface")
            else:
                gap=max(max(min(p[k] for p in points),-max(p[k] for p in points))-.5*extent[k] for k in range(3))
                if gap>span*margin:continue
                dist=max(0,gap)
            faces=[tuple(f.vertices) for f in mesh.loop_triangles]
            if obj==source:
                focus=BVHTree.FromPolygons(points,faces,all_triangles=True)
            elif dist==0 and len(faces)*len(focus_faces)<4000000:
                other=BVHTree.FromPolygons(points,faces,all_triangles=True)
                pairs=focus.overlap(other)
                count=len(pairs)
                if count:
                    # Require a strict crossing of both planes. Coplanar panels and end contacts are separate.
                    def cuts(face,other):
                        a,b,c=face
                        n=(b-a).cross(c-a).normalized()
                        sides=[(p-a).dot(n) for p in other]
                        return min(sides)<-span*1e-5 and max(sides)>span*1e-5
                    for i,j in pairs[:5000]:
                        one=[focus_points[k] for k in focus_faces[i]]
                        two=[points[k] for k in faces[j]]
                        if cuts(one,two) and cuts(two,one):
                            crossings.append(obj.name)
                            break
                if count:
                    hits.append((obj.name,count))
            elif dist==0:
                skipped.append(obj.name)
            if obj==source:focus_faces=faces; focus_points=points
            offset=len(vertices)
            vertices.extend(points)
            triangles.extend((a+offset,b+offset,c+offset) for a,b,c in faces)
            parts.extend([obj.name]*len(faces))
            # Illustrative object colours, never sent as material evidence.
            if obj==source:color=(248,179,77)
            elif obj.type=='FONT':color=(236,246,255)
            else:
                v=zlib.crc32(obj.name.encode())
                color=(76+v%72,120+(v>>8)%74,140+(v>>16)%72)
            colors.extend([color]*len(faces))
        finally:
            ev.to_mesh_clear()
    tree=BVHTree.FromPolygons(vertices,triangles,all_triangles=True)
    axis=min(range(3),key=lambda i:extent[i]) if VIEW=="auto" else "xyz".index(VIEW[-1])
    sign=(-1 if center[axis]<0 else 1) if VIEW=="auto" else (-1 if VIEW.startswith("-") else 1)
    normal=Vector([sign if i==axis else 0 for i in range(3)])
    up=Vector((0,0,1)) if axis!=2 else Vector((0,1,0))
    right=up.cross(normal).normalized()
    # One small, unlit sheet: full face and grazing view with neighbouring geometry.
    w,h=456,364
    def shot(n):
        side=up.cross(n).normalized()
        pitch=max(sum(abs(side[k])*extent[k] for k in range(3))/w,
                  sum(abs(up[k])*extent[k] for k in range(3))/h,span*.35/w)*1.23
        depth=.5*sum(abs(n[k])*extent[k] for k in range(3))+span*margin
        origin=n*depth+up*pitch*(h-1)/2-side*pitch*(w-1)/2
        dx=side*pitch
        dy=up*pitch
        pixels=[]
        cast=tree.ray_cast
        cast_target=focus.ray_cast
        occluders={}
        direction=-n
        visible=0
        for y in range(h):
            row=bytearray()
            pt=origin-dy*y
            for x in range(w):
                _,face,i,_=cast(pt,direction,depth*2)
                if i is None: row.extend((22,27,35))
                else:
                    if parts[i]==TARGET:visible+=1
                    elif cast_target(pt,direction,depth*2)[2] is not None:
                        # A nearer surface can hide text without intersecting it.
                        obj=parts[i]
                        occluders[obj]=occluders.get(obj,0)+1
                    k=.44+.56*abs(face.dot(n))
                    row.extend(int(k*v) for v in colors[i])
                pt+=dx
            pixels.append(row)
        return pixels,visible,dict(projected=visible+sum(occluders.values()),visible=visible,
            blocked_by=sorted(occluders.items(),key=lambda v:-v[1])[:8])
    a,first,straight=shot(normal)
    b,second,angled=shot((normal*.42+right*.9075).normalized())
    raw=b"".join(b"\0"+x+bytes((9,12,16))*4+y for x,y in zip(a,b))
    def chunk(tag,data):
        return struct.pack(">I",len(data))+tag+data+struct.pack(">I",zlib.crc32(tag+data))
    png=b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",w*2+4,h,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(raw,3))+chunk(b"IEND",b"")
    hits.sort(key=lambda p:-p[1])
    report=dict(target=TARGET,extent=[round(x,8) for x in extent],axis=("+" if sign>0 else "-")+"xyz"[axis],target_pixels=[first,second],projection=[straight,angled],
        crossing_candidates=crossings[:24],surface_contacts=hits[:22],contacts_total=len(hits),unchecked=len(skipped)+max(0,len(nearby)-96),
        examples_skipped=skipped[:6],file="renders/"+LABEL+".png",
        note="Technical cutaway: amber target, synthetic colors, face and angled view. Depth clipped to local area. Triangle contacts include intentional joints. Not a material or clearance test.")
    with (out/(LABEL+".png")).open("xb") as dst:dst.write(png)
    print(json.dumps(report,ensure_ascii=False))
inspect_detail()
'''


def detail_code(folder,label,name,view):
    import re
    if not re.fullmatch(r"detail-[a-f0-9]{16}",label) or not isinstance(name,str) or not name.strip() or len(name)>256:
        raise ValueError("Choose one named Blender object")
    if view not in ("auto","+x","-x","+y","-y","+z","-z"):
        raise ValueError("Use --view auto, +x, -x, +y, -y, +z or -z")
    return f"exec({DETAIL!r},dict(OUTPUT={str(folder)!r},LABEL={label!r},TARGET={name!r},VIEW={view!r}))"


def read_detail(reply,remote):
    """Read the matching JSON line from BlenderMCP output. Never forward raw tool output."""
    import json
    rows=[v.get("text","") for v in (reply.get("content") or []) if isinstance(v,dict)]
    value=reply.get("structuredContent")
    if isinstance(value,dict):
        rows.append(value.get("result",""))
    for row in rows:
        if not isinstance(row,str):continue
        pos=row.find('{"target":')
        if pos<0:continue
        try:
            data,_=json.JSONDecoder().raw_decode(row[pos:pos+32000])
            if data.get("file")!=remote:continue
            found=data["crossing_candidates"]
            if not isinstance(found,list) or not all(isinstance(n,str) for n in found):continue
            return data
        except (ValueError,KeyError,AttributeError,TypeError):
            continue
    return None


def load_baseline(path,target,view):
    from pathlib import Path
    import json
    path=Path(path)
    if path.suffix.lower()!=".json" or not path.is_file() or path.stat().st_size>32000:
        raise ValueError("Use a previous detail JSON file, up to 32 KB")
    data=json.loads(path.read_text("utf8"))
    if not isinstance(data,dict) or data.get("target")!=target or data.get("axis") not in ("+x","-x","+y","-y","+z","-z"):
        raise ValueError("The prior check must describe the same object")
    if view not in ("auto",data["axis"]):
        raise ValueError("Use the previous axis or omit --view")
    visibility(data)
    if type(data.get("unchecked"))!=int or not 0<=data["unchecked"]<=10000000:raise ValueError("Invalid detail report")
    return data


def visibility(row):
    try:
        v=row["projection"][0]
        a,b=v["visible"],v["projected"]
        if type(a)==type(b)==int and 0<=a<=b<=456*364 and b>0:
            return a,b
    except (IndexError,KeyError,TypeError):
        pass
    raise ValueError("No measurable direct projection")


def compare_detail(before,after):
    """Only quantify comparable projections. Never infer a successful repair."""
    if not before or not after:return None
    if before.get("target")!=after.get("target") or before.get("axis")!=after.get("axis"):
        return "Incomparable object or axis"
    try:
        v0,total=visibility(before)
        v1,total1=visibility(after)
    except ValueError:
        return "No measurable direct projection"
    if not before.get("extent") or before["extent"]!=after.get("extent") or total!=total1:
        return "Target size or projection changed. Inspect both views separately."
    return (f"Direct {after['axis']}, visible pixels {v0}/{total} -> {v1}/{total}. "
            f"Unchecked neighbors {int(before.get('unchecked',0))} -> {int(after.get('unchecked',0))}. "
            "Local view only, verify actual clearance.")


def add_report(progress,reply,remote,comparison=None):
    data=read_detail(reply,remote)
    if not data:return False
    try:
        found=data["crossing_candidates"]
        note="Triangle crossing candidates: "+(", ".join(found[:9]) or "none in checked subset")
        note+=". Unchecked neighbors: "+str(int(data["unchecked"]))
        tests=[dict(view=remote,test="Local geometry "+str(data["target"])[:48],actual=note[:175])]
        for angle,projection in zip(("direct","angled"),data.get("projection") or []):
            if not isinstance(projection,dict) or not projection.get("blocked_by"):continue
            blockers=", ".join(str(n)[:44]+" "+str(int(c)) for n,c in projection["blocked_by"][:3])
            msg=f"{int(projection['visible'])}/{int(projection['projected'])} px visible. In front: {blockers}"
            tests.append(dict(view=remote,test="Projection "+angle,actual=msg[:145]))
        if comparison:
            tests.append(dict(view=remote,test="Before and after",actual=comparison[:145]))
        review=progress.setdefault("checkpoints",{}).setdefault("review",{})
        review["tests"]=(tests+list(review.get("tests") or []))[:12]
        return True
    except (ValueError,KeyError,AttributeError,TypeError):
        return False

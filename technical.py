"""Bounded editor probes. Results are candidates for inspection, never proof of quality."""
BLENDER = r'''
import bpy, os, json, itertools
from mathutils import Vector
def audit_scene():
    issues = {}
    def note(kind, label):
        row = issues.setdefault(kind,dict(count=0,examples=[]))
        row["count"]+=1
        if len(row["examples"])<8:row["examples"].append(label)
    for library in bpy.data.libraries:
        if not os.path.isfile(bpy.path.abspath(library.filepath)):
            note("missing_library",library.name)
    for image in bpy.data.images:
        if image.source=="FILE" and not image.packed_file and image.filepath and not os.path.isfile(bpy.path.abspath(image.filepath,library=image.library)):
            note("missing_image",image.name)
    scene=bpy.context.scene
    for other in bpy.data.scenes:
        if other==scene:continue
        names=set(other.objects.keys())
        note("possible_startup_scene" if "Cube" in names and names <= {"Cube","Camera","Light"} else "additional_scene",other.name)
    dimensions={}
    if globals().get("measure"):
        group=scene.collection.children_recursive
        target=next((c for c in group if c.name==measure["collection"]),None)
        if target is None:raise ValueError("Collection not found in active scene")
        deps=bpy.context.evaluated_depsgraph_get()
        lo=[float("inf")]*3
        hi=[-float("inf")]*3
        count=0
        excluded=set()
        for name in measure["exclude"]:
            child=next((c for c in target.children_recursive if c.name==name),None)
            if child is None:raise ValueError("Unknown exclusion: "+name)
            excluded.update(child.all_objects)
        for ob in target.all_objects:
            if ob in excluded:continue
            if ob.hide_render or ob.type not in ("MESH","CURVE","SURFACE","FONT","META"):continue
            ev=ob.evaluated_get(deps)
            mesh=ev.to_mesh()
            try:
                world=ev.matrix_world
                for vertex in mesh.vertices:
                    for i,v in enumerate(world @ vertex.co):
                        lo[i]=min(lo[i],v)
                        hi[i]=max(hi[i],v)
                count+=len(mesh.vertices)
            finally:
                ev.to_mesh_clear()
        if not count:raise ValueError("Empty measurement collection")
        for axis,expected in measure["mm"].items():
            i="xyz".index(axis)
            value=(hi[i]-lo[i])*scene.unit_settings.scale_length*1000
            pct=100*(value-expected)/expected
            dimensions[axis]=dict(expected_mm=expected,estimated_mm=round(value,2),delta_pct=round(pct,2))
            if abs(pct)>measure["tolerance_pct"]:note("dimension_outside_tolerance",axis)
    if len(scene.objects)>2000:note("partial_object_scan",len(scene.objects))
    boxes=[]
    seen={}
    budget=150000
    for obj in itertools.islice(scene.objects,2000):
        for m in obj.modifiers:
            if m.type in ("ARMATURE","SHRINKWRAP","DATA_TRANSFER","MESH_DEFORM","SURFACE_DEFORM","LATTICE"):
                if not getattr(m,"object",None) and not getattr(m,"target",None):
                    note("missing_modifier_target",obj.name)
        if obj.type!="MESH":continue
        mesh=obj.data
        if not mesh.polygons:note("empty_mesh",obj.name)
        if min(abs(v) for v in obj.scale)<1e-6:note("collapsed_scale",obj.name)
        if obj.scale.x*obj.scale.y*obj.scale.z<0:note("negative_scale_export",obj.name)
        if budget>=len(mesh.loops):
            budget-=len(mesh.loops)
            if any(p.area<1e-12 for p in mesh.polygons):note("degenerate_face",obj.name)
            edges={}
            for p in mesh.polygons:
                for k in p.edge_keys:edges[k]=edges.get(k,0)+1
            if any(v>2 for v in edges.values()):note("multi_face_edge",obj.name)
            if any(v==1 for v in edges.values()):note("open_boundary_candidate",obj.name)
        else:note("topology_skipped",obj.name)
        if len(boxes)<160 and not obj.hide_render:
            pts=[obj.matrix_world@Vector(p) for p in obj.bound_box]
            bounds=tuple((min(p[i] for p in pts),max(p[i] for p in pts)) for i in range(3))
            key=(bounds,len(mesh.vertices),len(mesh.polygons))
            if key in seen:note("possible_duplicate",[obj.name,seen[key]])
            seen[key]=obj.name
            for other,box in boxes:
                if all(min(a[1],b[1])-max(a[0],b[0])>1e-4 for a,b in zip(bounds,box)):
                    note("bounds_overlap_only",[obj.name,other])
            boxes.append((obj.name,bounds))
    print(json.dumps(dict(scene=scene.name,file=bpy.data.filepath,dirty=bpy.data.is_dirty,
        saved=bpy.data.is_saved,objects=len(scene.objects),camera=bool(scene.camera),
        limits="2000 objects / 150k loops / 160 world bounds. Open edges and overlaps may be intentional.",
        dimensions=dimensions,findings=issues),ensure_ascii=False))
audit_scene()
'''

UNITY = r'''
var scene = UnityEngine.SceneManagement.SceneManager.GetActiveScene();
var report = new System.Text.StringBuilder();
report.AppendLine("scene="+scene.path+" dirty="+scene.isDirty+" compiling="+UnityEditor.EditorApplication.isCompiling+" playing="+UnityEditor.EditorApplication.isPlaying);
int scanned=0, missing=0, broken=0, shaders=0, ui=0, skipped=0, properties=0;
foreach(var root in scene.GetRootGameObjects()){
    foreach(var t in root.GetComponentsInChildren<UnityEngine.Transform>(true)){
        if(scanned>=2000) break;
        scanned++;
        int n=UnityEditor.GameObjectUtility.GetMonoBehavioursWithMissingScriptCount(t.gameObject);
        missing+=n;
        if(n>0 && missing<12)report.AppendLine("missing script "+t.name);
        var rect=t as UnityEngine.RectTransform;
        if(rect!=null && rect.gameObject.activeInHierarchy && (rect.rect.width<=0 || rect.rect.height<=0)){
            if(++ui<12)report.AppendLine("check UI size "+t.name);
        }
        var renderer=t.GetComponent<UnityEngine.Renderer>();
        if(renderer!=null)foreach(var mat in renderer.sharedMaterials){
            if(mat==null || mat.shader==null || !mat.shader.isSupported || mat.shader.name=="Hidden/InternalErrorShader"){
                if(++shaders<12)report.AppendLine("check material "+t.name);
            }
        }
        foreach(var component in t.GetComponents<UnityEngine.MonoBehaviour>()){
            if(!component)continue;
            if(properties>=30000){skipped++;continue;}
            try{
                using(var obj=new UnityEditor.SerializedObject(component)){
                    var prop=obj.GetIterator();
                    while(properties<30000 && prop.NextVisible(true)){
                        properties++;
                        if(prop.propertyType==UnityEditor.SerializedPropertyType.ObjectReference && prop.objectReferenceValue==null && prop.objectReferenceInstanceIDValue!=0){
                            if(++broken<12)report.AppendLine("broken reference "+t.name+"."+prop.propertyPath);
                        }
                    }
                }
            }catch(System.Exception){skipped++;}
        }
    }
    if(scanned>=2000)break;
}
return report.AppendLine("active scene sample="+scanned+"/2000 missing scripts="+missing+" broken refs="+broken+" properties="+properties+"/30000 skipped="+skipped+" shader candidates="+shaders+" UI candidates="+ui).ToString();
'''


def audit_code(measure=None):
    import math
    if measure is None:return BLENDER
    if not isinstance(measure,dict) or not isinstance(measure.get("collection"),str) or not measure["collection"].strip():
        raise ValueError("Specify the asset collection")
    exclude=measure.get("exclude",[])
    if not isinstance(exclude,list) or not all(isinstance(item,str) for item in exclude):
        raise ValueError("Expected excluded collection names")
    mm=measure.get("mm")
    tol=measure.get("tolerance_pct",2)
    if (not isinstance(mm,dict) or not mm or not set(mm)<=set("xyz")
        or any(type(v) not in (int,float) or not math.isfinite(v) or v<=0 for v in mm.values())
        or type(tol) not in (int,float) or not 0<=tol<=100):
        raise ValueError("Expected positive mm by x/y/z and tolerance_pct 0..100")
    return "measure="+repr(dict(collection=measure["collection"],mm=mm,exclude=exclude,tolerance_pct=tol))+"\n"+BLENDER


def verify(ws, scope, show, measure=None):
    code=audit_code(measure)
    probes = {
        "blender": [("scene",lambda: ws.blender_code("exec("+repr(code)+",{})"))],
        "unity": [("scene",lambda: ws.call("unity.execute_code",dict(action="execute",code=UNITY))),
                  ("console",lambda: ws.call("unity.read_console",dict(action="get",types=["error","warning"],count=20)))],
    }
    incomplete=[]
    for editor in ([scope] if scope else list(ws.clients)):
        for title, probe in probes[editor]:
            label=editor+"."+title
            print(label,flush=True)
            try:
                if not show(probe()):
                    incomplete.append(label)
            except Exception as exc:
                incomplete.append(label+" "+type(exc).__name__)
    if incomplete:
        raise ValueError("Inspection incomplete: "+", ".join(incomplete))

def silhouette(reference, result, output=None):
    """Aligned alpha or binary masks only. No camera inference or automatic warping."""
    import io
    from PIL import Image, ImageChops, ImageOps
    def mask(raw):
        with Image.open(io.BytesIO(raw),formats=["PNG","WEBP"]) as im:
            if im.width*im.height>12000000:
                raise ValueError("Reduce mask size")
            im=ImageOps.exif_transpose(im)
            if "A" in im.getbands() and im.getchannel("A").getextrema()==(0,255):
                channel=im.getchannel("A")
            elif im.mode in ("L","1") and len(im.getcolors(2) or [])==2:
                channel=im.convert("L")
                if channel.getextrema()!=(0,255):
                    raise ValueError("Use black and white masks")
            else:
                raise ValueError("Use transparent background or black background with white foreground")
            return channel.point(lambda p:255 if p>=128 else 0)
    a,b=mask(reference),mask(result)
    if a.size!=b.size:
        raise ValueError("Align camera, crop, scale and pixel dimensions before comparing masks")
    missing=ImageChops.subtract(a,b)
    extra=ImageChops.subtract(b,a)
    common=ImageChops.darker(a,b)
    union=ImageChops.lighter(a,b).histogram()[255]
    report=dict(iou=round(common.histogram()[255]/union,4),missing_px=missing.histogram()[255],
                extra_px=extra.histogram()[255],missing_box=missing.getbbox(),extra_box=extra.getbbox())
    if output:
        # Use local windows to expose small, distant defects even at high overall IoU.
        report["regions"] = _difference_regions(missing, extra)
        _publish_png(Image.merge("RGB",(a,b,b)),output)
    return report


def _difference_regions(missing, extra):
    """Densest non-overlapping windows for local review, not a defect classifier."""
    w,h=missing.size
    if min(w,h)<8:
        return {}
    dx,dy=w//4,h//4
    candidates=[]
    for row in range(7):
        for col in range(7):
            x,y=round(col*(w-dx)/6),round(row*(h-dy)/6)
            box=(x,y,x+dx,y+dy)
            red,cyan=[im.crop(box).histogram()[255] for im in (missing,extra)]
            if red+cyan:
                candidates.append((red+cyan,x,y,red,cyan))
    regions={}
    chosen=[]
    for _,x,y,red,cyan in sorted(candidates,reverse=True):
        if any(abs(x-a)<dx and abs(y-b)<dy for a,b in chosen):
            continue
        chosen.append((x,y))
        box=[x/w,y/h,(x+dx)/w,(y+dy)/h]
        regions[f"{len(chosen)} missing {red}px extra {cyan}px"]=[box,box]
        if len(chosen)==4:
            break
    return regions


def _publish_png(image, output):
    """Link the completed file into place without overwriting another run."""
    import os
    import tempfile
    from pathlib import Path
    stream=tempfile.NamedTemporaryFile(dir=Path(output).parent,delete=False)
    temporary=Path(stream.name)
    try:
        with stream:
            image.save(stream,format="PNG")
        if os.name=="nt":
            temporary.rename(output)  # Windows refuses replacement.
        else:
            os.link(temporary,output)
    finally:
        temporary.unlink(missing_ok=True)


def compare_views(reference, result, output, spec):
    """Local paired crops. Only explicit matching anchors enable 2D measurements."""
    import hashlib
    import io
    from pathlib import Path
    from PIL import Image, ImageDraw, ImageOps

    if not isinstance(spec, dict) or set(spec) - {"regions", "anchors"}:
        raise ValueError("Expected {regions: {label: [photo_box, render_box]}, anchors?: [photo_box, render_box]}")
    regions = spec.get("regions", {})
    if not isinstance(regions, dict) or len(regions)>4:
        raise ValueError("Use up to four named regions")
    output = Path(output)
    if output.suffix.lower() != ".png":
        raise ValueError("Choose a new .png sheet")
    if output.exists():
        raise FileExistsError(str(output))

    def boxes(pair):
        if not isinstance(pair,list) or len(pair)!=2:
            raise ValueError("Each pair needs a reference box and a result box")
        for box in pair:
            if (not isinstance(box,list) or len(box)!=4 or
                not all(type(x) in (int,float) and 0<=x<=1 for x in box) or
                box[0]>=box[2] or box[1]>=box[3]):
                raise ValueError("Use normalized [left, top, right, bottom] from the upper left")
        return pair

    anchors = boxes(spec["anchors"]) if "anchors" in spec else None
    if anchors and not regions:
        raise ValueError("Select a feature to measure relative to the anchors")
    for name,pair in regions.items():
        if not isinstance(name,str) or not name.strip() or len(name)>80:
            raise ValueError("Use short non-empty feature names")
        boxes(pair)

    def relative(box, anchor):
        x,y,r,b=box
        l,t,u,v=anchor
        return (((x+r)/2-l)/(u-l), ((y+b)/2-t)/(v-t), (r-x)/(u-l), (b-y)/(v-t))

    rows=[]
    for number,(label,pair) in enumerate(regions.items(),1):
        row=dict(number=number,label=label,boxes=pair)
        if anchors:
            a,b=[relative(box,anchor) for box,anchor in zip(pair,anchors)]
            row["delta_pct"]={key:round(100*(y-x),2) for key,x,y in zip(("cx","cy","width","height"),a,b)}
        rows.append(row)

    sheet=Image.new("RGB",(1280,616+364*len(rows)),"#10161e")
    draw=ImageDraw.Draw(sheet)
    sources=[]
    for side,path in enumerate((reference,result)):
        with Path(path).open("rb") as src:
            raw=src.read(32*1024*1024+1)
        if len(raw)>32*1024*1024:
            raise ValueError("Reduce file size to 32 MiB or less")
        digest=hashlib.sha256(raw).hexdigest()
        if side and sources[0]["sha256"]==digest:
            raise ValueError("Reference and result are the same file content")
        with Image.open(io.BytesIO(raw),formats=["PNG","JPEG","WEBP"]) as src:
            if src.width*src.height>24000000 or getattr(src,"is_animated",False):
                raise ValueError("Use a still image up to 24 MP")
            image=ImageOps.exif_transpose(src)
        if "A" in image.getbands() or "transparency" in image.info:
            rgba=image.convert("RGBA")
            image=Image.new("RGB",rgba.size,"#545b63")
            image.paste(rgba,mask=rgba.getchannel("A"))
            del rgba
        else:
            image=image.convert("RGB")
        sources.append(dict(sha256=digest,size=image.size))
        left=side*640+12
        accent=("#84e6cd","#ffbe78")[side]
        def tile(im,top,height,title):
            draw.text((left+4,top+5),title,fill=accent)
            scale=min(616/im.width,(height-28)/im.height)
            size=tuple(max(1,round(k*scale)) for k in im.size)
            thumb=im.resize(size,Image.Resampling.LANCZOS)
            x,y=left+(616-thumb.width)//2,top+24+(height-28-thumb.height)//2
            sheet.paste(thumb,(x,y))
            return x,y,thumb.width,thumb.height
        x,y,w,h=tile(image,4,600,("01   REFERENCE","02   BLENDER")[side]+"     %d x %d"%image.size)
        for n,pair in enumerate(([anchors] if anchors else [None])+list(regions.values())):
            if not pair:
                continue
            box=pair[side]
            pixels=[round(f*d) for f,d in zip(box,image.size*2)]
            if pixels[2]-pixels[0]<2 or pixels[3]-pixels[1]<2:
                raise ValueError("Region too small for source resolution")
            rect=[round(p+v*d) for p,v,d in zip((x,y,x,y),box,(w,h,w,h))]
            color=accent if n else "#ffffff"
            draw.rectangle(rect,outline=color,width=2)
            if n:
                draw.text((rect[0]+3,rect[1]+2),str(n),fill=color,stroke_width=2,stroke_fill="black")
                top=608+(n-1)*364
                draw.line((left,top,left+615,top),fill="#36404d")
                tile(image.crop(pixels),top+4,356,"DETAIL %02d   /   %d x %d px"%(n,pixels[2]-pixels[0],pixels[3]-pixels[1]))
        del image

    _publish_png(sheet,output)
    report=dict(sheet=str(output),sources=sources,regions=rows,
                inspect="Open the sheet. Check missing and extra parts, feature counts, spacing and joints. Inspect uncertain depth in Blender.")
    if anchors:
        report.update(anchors=anchors,units="Result minus reference, percent of anchor width/height. Right and down positive. Manual boxes, comparable views only. Not physical dimensions.")
    return report

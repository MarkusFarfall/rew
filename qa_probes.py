"""Read-only editor probes. The desktop only accepts receipts for these exact programs."""
BLENDER = r'''
def assembly_review():
    import bpy, math, re, json, time
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from mathutils.geometry import intersect_line_line_2d as intersect
    start=time.monotonic()
    ctx=bpy.context
    graph=ctx.evaluated_depsgraph_get()
    def seconds():return time.monotonic()-start
    partial=set()
    issues={}
    tests=0
    objects={}
    cache={}
    candidates=[]
    sheet=[]
    roles=[
      ("flex",r"cord|cable|hose|strap|rope|провод|шнур|кабел|шланг|ремен"),
      ("mount",r"hook|latch|buckle|anchor|bracket|крюк|защёлк|кронштейн|креплен|пряжк"),
      ("decor",r"letter|decal|label|logo|эмблем|надпис|букв|строчк|side.?rib|stitch"),
      ("tire",r"tyre|tire|tread|shoulder.?lug|(?<![а-яё])шина|покрыш|протектор|резина"),
      ("drive",r"gearbox|transmission|driveshaft|crankshaft|\bgear\b|шестерн|кардан|коробка передач|вал кпп|коленвал"),
      ("arch",r"крыло (?:перед|зад)|коляска . крыло|fender|mudguard|fairing|wheel.?arch|арка|подкрыл|брызговик"),
      ("wheel",r"wheel|колес|колёс|запаск"),
      ("door",r"door|drawer|двер|ящик"),
      ("clothing",r"cloth|shirt|jacket|dress|pants|skirt|sleeve|брюк|куртк|одежд|рукав|плать|юбк"),
      ("eye",r"eye|iris|cornea|зрач|глаз"),
      ("beak",r"beak|клюв|mandible"),
      ("wing",r"wing|feather|крыл|перья|перо|оперен"),
      ("seat",r"seat|chair|bench|диван|сиден|кресло"),
      ("leg",r"leg|foot|toe|ножк|лапа|пальц"),
      ("frame",r"frame|fork|chain|handle|hinge|рама|вилка|цепь|петл|ручк"),
      ("panel",r"panel|floor|wall|shelf|board|table|desk|полка|стен|панел|стол|настил"),
      ("body",r"body|skin|head|quarter|torso|hull|shell|кузов|голов|тело|корпус"),
      ("plate",r"plate|номер|таблич")]
    patterns=[(k,re.compile(p,re.I)) for k,p in roles]
    def role(o):
        return next((k for k,p in patterns if p.search(o.name)), "part")
    def add(priority,kind,a,b="",value=1):
        key=kind,a,b
        if key not in issues: issues[key]=[priority,kind,a,b,value]
    def note(reason):partial.add(reason)
    def check_contour(o):
        if o.type!='MESH':return
        if len(o.data.polygons)>12000:
            note("dense-contours")
            return
        for p in o.data.polygons:
            n=len(p.vertices)
            if n<5:continue
            if n>180:note("dense-contours");continue
            if seconds()>2:note("contour-budget");break
            normal=p.normal
            if normal.length<.5:continue
            vs=[o.data.vertices[i].co for i in p.vertices]
            span=max((v-vs[0]).length for v in vs)
            if any(abs((v-vs[0]).dot(normal))>span*.0001 for v in vs):continue
            axis=max(range(3),key=lambda i:abs(normal[i]))
            pts=[Vector([v[i] for i in range(3) if i!=axis]) for v in vs]
            edges=list(zip(pts,pts[1:]+pts[:1]))
            cuts=sum(1 for i,(a,b) in enumerate(edges) for j,(c,d) in enumerate(edges)
                if j>i+1 and (i,j)!=(0,n-1) and intersect(a,b,c,d) is not None)
            if cuts:
                add(0,"contour",o.name,"",cuts)
                return
    if ctx.mode!="OBJECT":note("edit-mode")
    marks=re.compile(r"decal|sticker|icon|logo|print|label|signage|надпис|значок|иконк|наклейк|логотип",re.I)
    for o in ctx.scene.objects:
        if len(objects)>=2500 or seconds()>1.2:note("scene-budget");break
        if o.type not in ("MESH","CURVE","FONT","SURFACE") or not o.visible_get():continue
        if o.type=="MESH" and any(m.type=="ARMATURE" and m.show_viewport and not m.object for m in o.modifiers):
            add(1,"rig",o.name)
        if o.type=="FONT":continue
        if o.type=="MESH" and marks.search(o.name):
            for slot in list(o.material_slots)[:4]:
                mat=slot.material
                if not mat or not mat.node_tree:continue
                for node in mat.node_tree.nodes:
                    if node.type!="TEX_IMAGE" or not node.image or not any(z.is_linked for z in node.outputs):continue
                    if not node.image.has_data and not (node.image.packed_file and node.image.packed_file.size<524288):continue
                    side=min(node.image.size)
                    if 0<side<128:add(1,"small-decal",o.name,node.image.name,side)
        obj=o.evaluated_get(graph)
        box=list(zip(*(obj.matrix_world@Vector(c) for c in obj.bound_box)))
        lo=tuple(map(min,box)); hi=tuple(map(max,box))
        r=role(o)
        if r=="decor":continue
        if any(not math.isfinite(x) for x in lo+hi):note("invalid-bounds");continue
        objects[o]=(lo,hi,r)
    # A sweep avoids an all-pairs mesh test. Treat functional pairs before generic contact.
    def rank(a,b):
        pair={a,b}
        if pair in ({"drive","arch"},{"drive","seat"},{"door","seat"},{"door","panel"},{"wing","body"},{"clothing","body"}):return 0
        if "flex" in pair and a!=b:return 1
        if pair & {"wheel","tire"}:
            if pair & {"arch","door","panel","seat","body"}:return 0
            if pair & {"frame","plate"}:return 1
            if pair<={"tire","wheel"}:return 5
        if pair & {"beak","eye","clothing","wing","door","leg","plate"} and a!=b:return 1
        if a!=b:return 2
        return 3
    active=[]
    high_complete=True
    for o,(lo,hi,r) in sorted(objects.items(),key=lambda e:e[1][0][0]):
        if seconds()>1.65:high_complete=False;note("pair-budget");break
        active=[q for q in active if objects[q][1][0]>=lo[0]]
        for q in active:
            x,y,s=objects[q]
            if x[1]>hi[1] or y[1]<lo[1] or x[2]>hi[2] or y[2]<lo[2]:continue
            priority=rank(r,s)
            if priority==5 and o.parent and o.parent==q.parent:continue
            if len(candidates)>=32000:
                note("pair-budget")
                if priority>1:continue
                if len(candidates)>=50000:high_complete=False;break
            candidates.append((priority,q,o))
        active.append(o)
    for o in sorted(objects,key=lambda o:objects[o][2] not in ('arch','panel','body','door')):
        if seconds()>2:note("contour-budget");break
        check_contour(o)
    high_complete=high_complete and not (partial-{"pair-budget"})
    def mesh(o):
        if o in cache:return cache[o]
        ev=o.evaluated_get(graph)
        if ev.type=='MESH' and len(ev.data.vertices)>130000:note("dense-mesh");return None
        m=ev.to_mesh()
        try:
            if not m or not m.polygons or len(m.vertices)>130000:note("empty-or-dense");return None
            m.calc_loop_triangles()
            if len(m.loop_triangles)>170000:note("dense-mesh");return None
            v=[ev.matrix_world@p.co for p in m.vertices]
            f=[tuple(p.vertices) for p in m.loop_triangles]
            if sum(len(k[1]) for k in cache.values())+len(f)>400000:cache.clear()
            cache[o]=(v,f,BVHTree.FromPolygons(v,f,all_triangles=True))
            return cache[o]
        finally:ev.to_mesh_clear()
    def cuts(t,u,eps):
        a,b,c=t
        n=(b-a).cross(c-a).normalized()
        vals=[n.dot(p-a) for p in u]
        return min(vals)<-eps and max(vals)>eps
    def section(A,B,face,other,priority):
        # Cut through an actual edge/face intersection, not the centre of the bounds.
        from mathutils.geometry import intersect_ray_tri
        hits=[]
        for one,two in ((face,other),(other,face)):
            for a,b in zip(one,one[1:]+one[:1]):
                p=intersect_ray_tri(*two,b-a,a,True)
                if p is not None and (p-a).length<=(b-a).length:hits.append(p)
        if len(hits)<2:return
        axis=max(range(3),key=lambda i:max(p[i] for p in hits)-min(p[i] for p in hits))
        center=sum(hits,Vector((0,0,0)))/len(hits)
        scale=max(.00001,min((Vector(objects[o][1])-Vector(objects[o][0])).length for o in (aobj,bobj))*.074)
        def lines(data):
            v,f,_=data
            seg=[]
            for i,j,k in f:
                if v[i][axis]<center[axis] and v[j][axis]<center[axis] and v[k][axis]<center[axis]:continue
                if v[i][axis]>=center[axis] and v[j][axis]>=center[axis] and v[k][axis]>=center[axis]:continue
                line=[]
                for u,w in ((v[i],v[j]),(v[j],v[k]),(v[k],v[i])):
                    if (u[axis]<center[axis])!=(w[axis]<center[axis]):
                        p=u.lerp(w,(center[axis]-u[axis])/(w[axis]-u[axis]))-center
                        line.extend(round(100*p[h]/scale) for h in range(3) if h!=axis)
                if len(line)==4 and line[:2]!=line[2:] and max(map(abs,line))<20000 and all(min(line[d::2])<145 and max(line[d::2])>-145 for d in (0,1)):seg.append(tuple(line))
            return sorted(set(seg),key=lambda l:min(l[0]**2+l[1]**2,l[2]**2+l[3]**2))[:120]
        aa,bb=lines(A),lines(B)
        if aa and bb:sheet[:]=[dict(priority=priority,axis='XYZ'[axis],at=round(center[axis],5),a=aa,b=bb,objects=[aobj.name,bobj.name])]
    for rank_value,aobj,bobj in sorted(candidates,key=lambda f:f[0]):
        if seconds()>3.0 or tests>=18000:
            if rank_value==0:high_complete=False
            note("pair-budget");break
        A=mesh(aobj);B=mesh(bobj)
        if not A or not B:
            if rank_value==0:high_complete=False
            continue
        v,f,t=A;u,h,z=B
        if len(f)*len(h)>400000000:
            if rank_value==0:high_complete=False
            note("dense-pair");continue
        eps=max(1e-8,min((Vector(objects[o][1])-Vector(objects[o][0])).length for o in (aobj,bobj))*1e-5)
        tests+=1
        pairs=t.overlap(z)
        for i,j in pairs[:2500]:
            one=[v[k] for k in f[i]];two=[u[k] for k in h[j]]
            if cuts(one,two,eps) and cuts(two,one,eps):
                ra,rb=objects[aobj][2],objects[bobj][2]
                p=0 if rank_value==0 and ("tire" in (ra,rb) or {ra,rb}=={"drive","arch"}) else 1 if rank_value<=1 else 2
                if p==0 and "panel" in (ra,rb):
                    panel,tire=(aobj,bobj) if ra=="panel" else (bobj,aobj)
                    lower,upper,_=objects[tire]
                    # A support plane under a tyre can intentionally intersect a soft contact patch.
                    if objects[panel][1][2] < lower[2]+(upper[2]-lower[2])*.15:p=2
                add(p,"cross",aobj.name,bobj.name)
                if not sheet or p<sheet[0]['priority']:section(A,B,one,two,p)
                break
        else:
            if len(pairs)>2500:
                if rank_value==0:high_complete=False
                note("contact-budget")
    if not objects:note("empty-scene")
    if seconds()<3.0:
        for o in ctx.scene.objects:
            if seconds()>3.1:note("driver-budget");break
            if o.animation_data and o.visible_get():
                for d in o.animation_data.drivers:
                    if not d.mute and (not d.is_valid or not d.driver.is_valid):add(0,"invalid-driver",o.name,d.data_path)
    rows=sorted(issues.values(),key=lambda r:(r[0],r[1]!="contour",not re.search(r'fender|arch|mudguard|арка',r[2]+r[3],re.I),r[2],r[3]))
    # Reserve coverage across assemblies rather than repeating every lug, tooth or fastener.
    def family(s):return re.sub(r'(tyre|tread|shoulderlugs|[. _-]?\d+$)','',s.lower())
    seen=set();first=[];rest=[]
    for row in rows:
        group=(row[1],*sorted(family(s) for s in row[2:4]))
        (rest if group in seen else first).append(row)
        seen.add(group)
    findings=sorted(first+rest,key=lambda r:(r[0],r[1] not in ("small-decal","invalid-driver")))[:36]
    import hashlib
    inventory=hashlib.sha256(json.dumps(sorted((o.name,o.type) for o in objects)).encode()).hexdigest()
    urgent=[r for r in first if r[0]==0]
    # Never force image decoding for a memory estimate.
    import os
    resources=dict(external=0,duplicates=0,loaded=0,decoded_mib=0,unloaded=0,limited=0)
    seen=set()
    pixels=0
    for index,img in enumerate(bpy.data.images):
        if index>=4096:
            resources["limited"]=1
            break
        if img.source!="FILE" or img.packed_file or not img.filepath:continue
        resources["external"]+=1
        k=(os.path.normcase(os.path.normpath(bpy.path.abspath(img.filepath,library=img.library))),img.colorspace_settings.name,img.alpha_mode)
        if k in seen:resources["duplicates"]+=1
        seen.add(k)
        if img.has_data:
            resources["loaded"]+=1
            pixels+=img.size[0]*img.size[1]*(16 if img.is_float else 4)
        else:resources["unloaded"]+=1
    resources["decoded_mib"]=min(100000000,pixels//1048576)
    print("STUDIO_QA "+json.dumps(dict(resources=resources,scene=ctx.scene.name,checked=tests,objects=len(objects),total=len(rows),
        inventory=inventory,high_complete=bool(objects and high_complete and len(urgent)<=len(findings)),
        partial=sorted(partial),findings=findings,section=sheet[:1],ms=int(seconds()*1000)),ensure_ascii=False,separators=(',',':')))
assembly_review()
'''

UNITY = r'''
var watch=System.Diagnostics.Stopwatch.StartNew();
var scene=UnityEngine.SceneManagement.SceneManager.GetActiveScene();
var rows=new System.Collections.Generic.List<string>();
var flags=new System.Collections.Generic.List<string>();
int count=0, checks=0, total=0;
System.Func<string,string> esc = t => "\""+System.Text.RegularExpressions.Regex.Replace(t,@"[^\w .()\-]","_")+"\"";
System.Action<int,string,string,string,int> add = (sev,kind,a,b,n)=>{
 total++;
 if(rows.Count<36 || sev<=1){
    string row="["+sev+","+esc(kind)+","+esc(a)+","+esc(b)+","+n+"]";
    if(sev==0)rows.Insert(0,row);
    else if(sev==1){
      int pos=rows.FindIndex(x=>x.StartsWith("[2,")||x.StartsWith("[3,"));
      if(pos<0)rows.Add(row);else rows.Insert(pos,row);
    }else rows.Add(row);
    if(rows.Count>36)rows.RemoveAt(36);
 }
};
var documentType=System.Type.GetType("UnityEngine.UIElements.UIDocument, UnityEngine.UIElementsModule");
var scrollType=System.Type.GetType("UnityEngine.UI.ScrollRect, UnityEngine.UI");
var buttonType=System.Type.GetType("UnityEngine.UI.Button, UnityEngine.UI");
var graphicType=System.Type.GetType("UnityEngine.UI.Graphic, UnityEngine.UI");
var raycast=graphicType==null?null:graphicType.GetProperty("raycastTarget");
var eventsType=System.Type.GetType("UnityEngine.EventSystems.EventSystem, UnityEngine.UI");
var raycasterType=System.Type.GetType("UnityEngine.UI.GraphicRaycaster, UnityEngine.UI");
var interactable=buttonType==null?null:buttonType.GetMethod("IsInteractable",System.Type.EmptyTypes);
var corners=new UnityEngine.Vector3[4];
int buttons=0;
bool hasEvents=false, hasInput=false;
var inputType=System.Type.GetType("UnityEngine.EventSystems.BaseInputModule, UnityEngine.UI");
var pending=new System.Collections.Generic.Stack<UnityEngine.Transform>();
var colliders=new System.Collections.Generic.List<UnityEngine.Collider>();
if(!scene.isLoaded || UnityEditor.EditorApplication.isCompiling || UnityEditor.EditorApplication.isUpdating)
 flags.Add(esc("editor-busy"));
else foreach(var root in scene.GetRootGameObjects()) pending.Push(root.transform);
while(pending.Count>0){
 if(count>=8000||watch.ElapsedMilliseconds>1300){flags.Add(esc("scene-budget"));break;}
 var tr=pending.Pop();
 var go=tr.gameObject;
 if(!go.activeInHierarchy)continue;
 count++;
 for(int i=0;i<tr.childCount;i++)pending.Push(tr.GetChild(i));
 int missing=UnityEditor.GameObjectUtility.GetMonoBehavioursWithMissingScriptCount(go);
 if(missing>0)add(0,"missing-script",go.name,"",missing);
 var anim=go.GetComponent<UnityEngine.Animator>();
 if(anim!=null && anim.enabled && anim.runtimeAnimatorController==null && !anim.hasBoundPlayables)add(2,"animator",go.name,"",1);
 var mesh=go.GetComponent<UnityEngine.MeshCollider>();
 if(mesh!=null && mesh.enabled && mesh.sharedMesh==null)add(1,"empty-collider",go.name,"",1);
 var body=go.GetComponent<UnityEngine.Rigidbody>();
 if(body!=null && !body.isKinematic && body.detectCollisions && go.GetComponentInChildren<UnityEngine.Collider>()==null)add(1,"no-collider",go.name,"",1);
 if(eventsType!=null){
    var events=go.GetComponent(eventsType) as UnityEngine.Behaviour;
    if(events!=null && events.isActiveAndEnabled){
      hasEvents=true;
      if(inputType!=null)foreach(var module in go.GetComponents(inputType)){
        var behaviour=module as UnityEngine.Behaviour;
        if(behaviour!=null && behaviour.isActiveAndEnabled)hasInput=true;
      }
    }
 }
 if(documentType!=null && go.GetComponent(documentType)!=null && !flags.Contains(esc("ui-toolkit")))flags.Add(esc("ui-toolkit"));
 var button=buttonType==null?null:go.GetComponent(buttonType) as UnityEngine.Behaviour;
 var rect=tr as UnityEngine.RectTransform;
 if(button!=null && button.isActiveAndEnabled && rect!=null && raycast!=null &&
    (interactable==null || (bool)interactable.Invoke(button,null))){
    var canvas=go.GetComponentInParent<UnityEngine.Canvas>();
    if(canvas!=null && canvas.isActiveAndEnabled){
      var rootCanvas=canvas.rootCanvas;
      var area=rootCanvas.transform as UnityEngine.RectTransform;
      buttons++;
      bool receives=false;
      foreach(var graphic in go.GetComponentsInChildren(graphicType,false)){
        var behaviour=graphic as UnityEngine.Behaviour;
        if(behaviour!=null && behaviour.isActiveAndEnabled && (bool)raycast.GetValue(graphic,null)){receives=true;break;}
      }
      if(!receives)add(1,"button-raycast",go.name,canvas.name,1);
      var caster=raycasterType==null?null:canvas.GetComponent(raycasterType) as UnityEngine.Behaviour;
      if(raycasterType!=null && (caster==null || !caster.isActiveAndEnabled))add(1,"no-raycaster",go.name,canvas.name,1);
      bool stopGroups=false;
      for(var parent=tr;parent!=null && !stopGroups;parent=parent.parent){
        foreach(var group in parent.GetComponents<UnityEngine.CanvasGroup>()){
          if(!group.isActiveAndEnabled)continue;
          if(!group.blocksRaycasts || group.alpha<=0.001f){
            add(1,"canvas-group",go.name,parent.name,1);stopGroups=true;break;
          }
          if(group.ignoreParentGroups)stopGroups=true;
        }
      }
      if(area!=null && rootCanvas.renderMode!=UnityEngine.RenderMode.WorldSpace && area.rect.width>0 && area.rect.height>0){
        checks++;
        rect.GetWorldCorners(corners);
        var bounds=area.rect;
        float left=float.MaxValue,right=float.MinValue,top=float.MinValue,bottom=float.MaxValue;
        foreach(var point in corners){
          var local=area.InverseTransformPoint(point);
          left=UnityEngine.Mathf.Min(left,local.x); right=UnityEngine.Mathf.Max(right,local.x);
          bottom=UnityEngine.Mathf.Min(bottom,local.y); top=UnityEngine.Mathf.Max(top,local.y);
        }
        bool outside=right<=bounds.xMin || left>=bounds.xMax || top<=bounds.yMin || bottom>=bounds.yMax;
        float spill=UnityEngine.Mathf.Max(bounds.xMin-left,right-bounds.xMax,bounds.yMin-bottom,top-bounds.yMax);
        if(spill>0.5f || outside){
          var scroll=scrollType==null?null:go.GetComponentInParent(scrollType) as UnityEngine.Behaviour;
          if(scroll!=null && scroll.isActiveAndEnabled){
            if(!flags.Contains(esc("scroll-view")))flags.Add(esc("scroll-view"));
          }else add(1,outside?"ui-outside":"ui-clipped",go.name,rootCanvas.name,UnityEngine.Mathf.Clamp(UnityEngine.Mathf.CeilToInt(spill),1,1000000));
        }
      }
    }
 }
 var rt=tr as UnityEngine.RectTransform;
 if(rt!=null && (rt.rect.width<=0 || rt.rect.height<=0) && go.GetComponent<UnityEngine.CanvasRenderer>()!=null)add(2,"zero-ui",go.name,"",1);
 foreach(var c in go.GetComponents<UnityEngine.Collider>()){
   if(c.enabled && !c.isTrigger)colliders.Add(c);
 }
}
if(buttons>0 && !hasEvents && eventsType!=null && pending.Count==0 && UnityEngine.SceneManagement.SceneManager.sceneCount==1)
 add(1,"no-events",scene.name.Length>0?scene.name:"EventSystem","",buttons);
if(buttons>0 && hasEvents && !hasInput && inputType!=null && pending.Count==0 && UnityEngine.SceneManagement.SceneManager.sceneCount==1)
 add(1,"no-input-module","EventSystem","",buttons);
int tries=0;
var seen=new System.Collections.Generic.HashSet<UnityEngine.Collider>();
foreach(var a in colliders){
 if(tries>60000 || watch.ElapsedMilliseconds>1650)break;
 if(a.attachedRigidbody==null || a.attachedRigidbody.isKinematic)continue;
 if(!(a is UnityEngine.BoxCollider || a is UnityEngine.SphereCollider || a is UnityEngine.CapsuleCollider || (a is UnityEngine.MeshCollider && ((UnityEngine.MeshCollider)a).convex)))continue;
 seen.Add(a);
 foreach(var b in colliders){
  if(++tries>60000 || watch.ElapsedMilliseconds>1650)break;
  if(a.attachedRigidbody==b.attachedRigidbody || UnityEngine.Physics.GetIgnoreLayerCollision(a.gameObject.layer,b.gameObject.layer) || UnityEngine.Physics.GetIgnoreCollision(a,b) || !a.bounds.Intersects(b.bounds))continue;
  if(b.attachedRigidbody!=null && !b.attachedRigidbody.isKinematic && seen.Contains(b))continue;
  checks++;
  UnityEngine.Vector3 direction;
  float depth;
  if(UnityEngine.Physics.ComputePenetration(a,a.transform.position,a.transform.rotation,b,b.transform.position,b.transform.rotation,out direction,out depth)
    && depth>UnityEngine.Mathf.Max(a.contactOffset,b.contactOffset))add(1,"penetration",a.name,b.name,UnityEngine.Mathf.RoundToInt(depth*1000f));
 }
}
if(tries>60000 || watch.ElapsedMilliseconds>1650)flags.Add(esc("pair-budget"));
if(count==0)flags.Add(esc("empty-scene"));
return "STUDIO_QA {\"scene\":"+esc(scene.name)+",\"mode\":"+esc(UnityEditor.EditorApplication.isPlaying?"Play":"Edit")+",\"checked\":"+checks+",\"objects\":"+count+",\"total\":"+total+",\"partial\":["+string.Join(",",flags.ToArray())+"],\"findings\":["+string.Join(",",rows.ToArray())+"],\"ms\":"+watch.ElapsedMilliseconds+"}";
'''

"""Bounded editor-side recovery copies. Never replay the agent's operation."""
import json
import re
import sys
import secrets

BLENDER = r"""
def studio_recovery():
    import bpy,time,shutil,os,re
    from pathlib import Path
    root=Path(__ROOT__)
    if not root.is_absolute() or root.resolve()!=root or not root.is_dir():return "invalid project"
    scene=bpy.context.scene
    if not scene or bpy.context.mode!="OBJECT" or bpy.app.is_job_running("RENDER"):return "busy"
    src=Path(bpy.data.filepath)
    if not bpy.data.filepath or not src.is_file() or root not in src.resolve().parents:return "outside task or unsaved"
    if src.resolve().parent.name=="StudioRecovery":return "recovery file open"
    if src.stat().st_size>268435456 or shutil.disk_usage(root).free<1073741824:return "size or disk limit"
    folder=root/"StudioRecovery"
    if folder.resolve()!=folder:return "unsafe directory"
    folder.mkdir(exist_ok=True)
    copies=list(folder.glob("auto-*.blend"))
    if any(p.is_symlink() or not p.is_file() for p in copies):return "unsafe file"
    copies=sorted((p for p in copies if re.fullmatch(r"auto-(before|after)-[0-9a-f]{16}\.blend",p.name)),key=lambda p:p.stat().st_mtime_ns)
    if any(time.time()-p.stat().st_mtime<(10 if __BEFORE__ else 45) and ("-before-" if __BEFORE__ else "-after-") in p.name for p in copies):return "recent"
    dest=folder/__NAME__
    if dest.exists() or dest.is_symlink():return "occupied"
    if "FINISHED" not in bpy.ops.wm.save_as_mainfile(filepath=str(dest),copy=True,relative_remap=True,check_existing=False):return "save failed"
    if bpy.data.filepath!=str(src) or not dest.is_file() or dest.stat().st_size<64:return "verify manually"
    # Retire only generated snapshots after verifying the replacement. Keep the original baseline.
    total=sum(p.stat().st_size for p in copies)+dest.stat().st_size
    count=len(copies)+1
    for p in copies[1:]:
        if count<=12 and total<=536870912:break
        if p.is_symlink() or not p.is_file():continue
        size=p.stat().st_size
        p.unlink()
        total-=size
        count-=1
    return "copy "+str(dest)
print("STUDIO_RECOVERY",studio_recovery())
"""

UNITY = r"""
var scene=UnityEngine.SceneManagement.SceneManager.GetActiveScene();
if(UnityEditor.EditorApplication.isPlayingOrWillChangePlaymode || UnityEditor.EditorApplication.isUpdating || UnityEditor.EditorApplication.isCompiling ||
   !scene.IsValid() || !scene.isLoaded || !scene.path.StartsWith("Assets/") || UnityEditor.SceneManagement.EditorSceneManager.IsPreviewScene(scene))
    return "STUDIO_RECOVERY busy or unsaved";
var baseDir=System.IO.Path.GetDirectoryName(UnityEngine.Application.dataPath);
string rel="StudioBackups/"+__TASK__;
var parent=System.IO.Path.Combine(baseDir,"StudioBackups");
var folder=System.IO.Path.Combine(baseDir,rel);
var source=System.IO.Path.Combine(baseDir,scene.path);
if(!System.IO.File.Exists(source)||new System.IO.FileInfo(source).Length>268435456||
   new System.IO.DriveInfo(System.IO.Path.GetPathRoot(baseDir)).AvailableFreeSpace<1073741824)return "STUDIO_RECOVERY size or disk limit";
foreach(string d in new[]{parent,folder}){
 if(System.IO.Directory.Exists(d) && (System.IO.File.GetAttributes(d)&System.IO.FileAttributes.ReparsePoint)!=0)return "STUDIO_RECOVERY unsafe directory";
 System.IO.Directory.CreateDirectory(d);
}
long bytes=0;
var files=System.Array.FindAll(new System.IO.DirectoryInfo(folder).GetFiles("auto-*.unity"),
 f=>System.Text.RegularExpressions.Regex.IsMatch(f.Name,@"^auto-(before|after)-[0-9a-f]{16}\.unity$"));
System.Array.Sort(files,(a,b)=>a.LastWriteTimeUtc.CompareTo(b.LastWriteTimeUtc));
foreach(var f in files){
 if(f.Name.Contains(__BEFORE__?"-before-":"-after-") && (System.DateTime.UtcNow-f.LastWriteTimeUtc).TotalSeconds<(__BEFORE__?10:45))return "STUDIO_RECOVERY recent";
 bytes+=f.Length;
}

var dst=rel+"/"+__NAME__;
var full=System.IO.Path.Combine(baseDir,dst);
if(System.IO.File.Exists(full) || !UnityEditor.SceneManagement.EditorSceneManager.SaveScene(scene,dst,true) ||
   !System.IO.File.Exists(full) || new System.IO.FileInfo(full).Length<64)return "STUDIO_RECOVERY save failed";
bytes+=new System.IO.FileInfo(full).Length;
int count=files.Length+1;
for(int i=1;i<files.Length && (count>12||bytes>536870912);i++){
 var old=files[i];
 if((old.Attributes & System.IO.FileAttributes.ReparsePoint)!=0)continue;
 bytes-=old.Length;
 old.Delete();
 var sidecar=new System.IO.FileInfo(old.FullName+".meta");
 if(sidecar.Exists && (sidecar.Attributes & System.IO.FileAttributes.ReparsePoint)==0)sidecar.Delete();
 count--;
}
return "STUDIO_RECOVERY copy "+full;
"""

def program(editor,policy,before):
    task=policy["task"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",task):raise ValueError("invalid task")
    name="auto-"+("before" if before else "after")+"-"+secrets.token_hex(8)
    if editor=="blender":
        raw=BLENDER.replace("__BEFORE__",str(before)).replace("__NAME__",repr(name+".blend"))
        return raw.replace("__ROOT__",repr(policy["project"]))
    return UNITY.replace("__BEFORE__",str(before).lower()).replace("__TASK__",json.dumps(task)).replace("__NAME__",json.dumps(name+".unity"))

def executable(code):
    """Follow referenced module helpers, including indirect calls, without running the script."""
    import ast
    if len(code)>300000:return code
    try:
        tree=ast.parse(code)
        funcs={}
        live=[]
        for node in tree.body:
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and not node.decorator_list:
                funcs.setdefault(node.name,[]).append(node)
                live.append(node.args)  # default arguments run at declaration
                if node.returns:live.append(node.returns)
            else:live.append(node)
        parts=[]
        while live:
            node=live.pop()
            if not isinstance(node,ast.arguments):
                parts.append(ast.unparse(node))
            for sub in ast.walk(node):
                if isinstance(sub,ast.Name) and isinstance(sub.ctx,ast.Load):
                    if sub.id in {"globals","locals","eval","exec","vars"}:return code
                    live.extend(funcs.pop(sub.id,[]))
                if isinstance(sub,ast.arguments):
                    for arg in sub.defaults+sub.kw_defaults:
                        if arg is not None:parts.append(ast.unparse(arg))
        return "\n".join(parts)
    except (SyntaxError,ValueError,TypeError,RecursionError,OverflowError):
        return code

def mutation(editor,params):
    tool=params.get("name","")
    code=(params.get("arguments") or {}).get("code","")
    if not isinstance(code,str):return None
    if editor=="blender" and tool=="execute_blender_code":
        if "STUDIO_QA " in code or "STUDIO_RECOVERY" in code or "def studio_detail():" in code or "job.update(state=" in code:return None
        code=executable(code)
        if re.search(r"\.(?:remove|user_clear|clear_geometry|batch_remove|user_remap|delete|read_factory_settings|read_homefile|open_mainfile)\s*\(",code):return "destructive"
        if re.search(r"\b(?:drivers?_(?:add|remove)|keyframe_insert|from_pydata|primitive_\w+_add|link|unlink|new|transform|object\.join|modifier_apply)\s*\(|\.(?:location|rotation_euler|scale|parent|data|matrix_world|co|vertices|materials|default_value|hide_render|position)(?:\.[xyzw])?\s*(?:\[[^]]+\])?\s*[+*/-]?=(?!=)",code):return "edit"
    if editor=="unity" and tool in ("execute_code","manage_gameobject","manage_components","manage_ui","manage_scene","manage_material"):
        if "STUDIO_QA " in code or "STUDIO_RECOVERY" in code:return None
        action=str((params.get("arguments") or {}).get("action","")).lower()
        if action in ("delete","remove","destroy","load","new") or re.search(r"\b(?:DestroyImmediate|Destroy|OpenScene|NewScene|DeleteAsset)\s*\(",code):return "destructive"
        if action in ("create","modify","update","add","set","duplicate") or re.search(r"\b(?:AddComponent|SetActive|SetParent|SetDirty|MarkSceneDirty|Instantiate|GameObject|SetText|ApplyModifiedProperties)\s*[(<]|\.\w+\s*=(?!=)",code):return "edit"
    return None

def after_or_before(client,policy,before):
    import qa_checks
    editor=client.backend
    def invoke(code):
        args={"code":code}
        if editor=="unity":args["action"]="execute"
        return client._rpc("tools/call",dict(name=qa_checks.TOOLS[editor].split(".")[1],arguments=args))
    def notify(msg):
        print("STUDIO LOCAL:",msg,file=sys.stderr)
    if policy.get("backup"):
        try:
            result=invoke(program(editor,policy,before))
            text=str(result)
            if "STUDIO_RECOVERY copy " in text:
                notify("Recovery copy created. Verify and save deliverables separately. "+text.split("STUDIO_RECOVERY copy ",1)[1].split("'")[0][:240])
            elif "STUDIO_RECOVERY recent" not in text:
                reason=re.search(r"STUDIO_RECOVERY ([a-z ]{3,40})",text)
                notify("Recovery copy not confirmed ("+(reason[1] if reason else "editor response")+"). Save a separate version before further changes.")
        except Exception:
            notify("Recovery unavailable. Check editor state and save a separate version.")
    if before:return
    try:
        r=qa_checks.parse(invoke(qa_checks.CODE[editor]))
        data=dict(task=policy.get("goal",""),technical={editor:r})
        notify(json.dumps(dict(editor=editor,checked=r["checked"],partial=r["partial"],
                resources=r.get("resources",{}),inspect=qa_checks.ranked(data,editor,r)[:4],method=qa_checks.METHODS[qa_checks.focus(data,editor)]),ensure_ascii=False))
    except Exception:
        notify("No fresh measurement. Inspect before claiming success.")

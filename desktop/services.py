"""Local-only services for the Studio pipe."""
import hashlib,json,os,re,sqlite3,subprocess,tempfile,zipfile,shutil
from contextlib import closing
from pathlib import Path

def read_context(mcp,address,token,editors):
    class Reader(mcp.MCPClient):
        def _save_session(self,sid):
            self.session_id=sid
    result={}
    for name in editors:
        if name not in ("unity","blender"): continue
        client=Reader(address,token,name)
        client.ready=False
        try:
            client.list_all("tools")
            def invoke(tool,args):
                res=client.rpc("tools/call",dict(name=tool,arguments=args))
                if res.get("isError"): raise ValueError()
                data=res.get("structuredContent") or {}
                return data.get("data") or data.get("result") or res.get("content")
            if name=="unity":
                scene=invoke("manage_scene",{"action":"get_active"})
                result[name]={k:scene[k] for k in ("name","rootCount","isDirty","isLoaded") if k in scene}
                tree=invoke("manage_scene",{"action":"get_hierarchy","page_size":25,"max_depth":1})
                items=tree.get("items",[]) if isinstance(tree,dict) else tree
                result[name]["objects"]=[str(o.get("name"))[:60] for o in items if isinstance(o,dict) and o.get("name")][:25]
                try:
                    info=client.rpc("resources/read",{"uri":"mcpforunity://project/info"})
                    data=json.loads(info["contents"][0]["text"])
                    data=data.get("data",data)
                    project=Path(data.get("projectRoot") or data.get("projectPath") or "")
                    if project.is_absolute() and project.drive and not str(project).startswith("\\\\") and (project/"ProjectSettings/ProjectVersion.txt").is_file():
                        assets=project/"Assets"
                        if assets.is_dir() and assets.resolve().parent==project.resolve():
                            result[name]["assetFolders"]=sorted(p.name[:48] for p in assets.iterdir() if p.is_dir())[:18]
                        manifest=project/"Packages/manifest.json"
                        if manifest.is_file() and manifest.resolve().is_relative_to(project.resolve()) and manifest.stat().st_size<200000:
                            deps=json.loads(manifest.read_bytes())["dependencies"]
                            result[name]["installedPipelines"]=[p for p in ("universal","high-definition") if "com.unity.render-pipelines."+p in deps]
                    for key in ("unityVersion","renderPipeline","activeBuildTarget"):
                        if key in data:result[name][key]=str(data[key])[:80]
                except Exception:pass
            else:
                code="import bpy,json; print(json.dumps(dict(version=bpy.app.version_string,scene=bpy.context.scene.name,engine=bpy.context.scene.render.engine,count=len(bpy.context.scene.objects),objects=[(o.name,o.type) for o in list(bpy.context.scene.objects)[:25]],materials=len(bpy.data.materials),collections=[c.name for c in list(bpy.data.collections)[:12]])))"
                raw=invoke("execute_blender_code",{"code":code})
                if isinstance(raw,list):raw=raw[0]["text"]
                if isinstance(raw,dict):raw=raw["result"]
                result[name]=json.JSONDecoder().raw_decode(raw[raw.index("{"):])[0]
        except Exception:
            result.setdefault(name,{"status":"unavailable"})
    return result

def activity(path):
    if not path.exists():return []
    with closing(sqlite3.connect(path)) as db:
        db.row_factory=sqlite3.Row
        return [dict(row) for row in db.execute("""SELECT r.project,r.state,r.ts,substr(json_extract(r.body,'$.task'),1,90) title,
        substr(json_extract(r.body,'$.next'),1,160) next,
        coalesce((SELECT max(seq) FROM messages WHERE task=r.project AND kind IN ('reply','progress','image')),0) reply
        FROM revisions r JOIN (SELECT project,max(rev) rev FROM revisions GROUP BY project) x USING(project,rev)
        ORDER BY r.state='active' DESC,r.ts DESC LIMIT 100""")]

def timeline(path,name):
    with closing(sqlite3.connect(path)) as db:
        db.row_factory=sqlite3.Row
        return [dict(r) for r in db.execute("""SELECT rev,ts,state,substr(json_extract(body,'$.verified'),1,500) verified,
        substr(json_extract(body,'$.next'),1,300) next FROM revisions WHERE project=? ORDER BY rev DESC LIMIT 100""",(name,))]

def powershell(script,**env):
    subprocess.Popen([str(Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"),"-NoProfile","-NonInteractive","-Command",script],
        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW,env={**os.environ,**env})
alerts=False
monitor=None
def configure_alerts(path,enabled):
    import threading,time
    global alerts,monitor
    alerts=enabled
    def watch():
        cursor=None
        while alerts:
            try:
                if path.exists():
                    with closing(sqlite3.connect(path)) as db:
                        last=db.execute("SELECT coalesce(max(seq),0) FROM messages WHERE kind IN ('reply','progress','image')").fetchone()[0]
                    changed=cursor is not None and last>cursor
                    cursor=last
                    if changed and alerts:notify()
                else:cursor=0
            except (OSError,sqlite3.Error):pass
            time.sleep(3)
    if enabled and (monitor is None or not monitor.is_alive()):
        monitor=threading.Thread(target=watch,daemon=True)
        monitor.start()

def notify():
    powershell("""
    [Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime] > $null
    [Windows.Data.Xml.Dom.XmlDocument,Windows.Data.Xml.Dom.XmlDocument,ContentType=WindowsRuntime] > $null
    $xml=New-Object Windows.Data.Xml.Dom.XmlDocument
    $xml.LoadXml('<toast><visual><binding template="ToastGeneric"><text>Bridge Studio</text><text>New agent activity</text></binding></visual></toast>')
    $toast=[Windows.UI.Notifications.ToastNotification]::new($xml)
    [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Microsoft.Windows.PowerShell').Show($toast)
    """)

def upgrade(version,home,root):
    if not re.fullmatch(r"\d+\.\d+\.\d+",version) or tuple(map(int,version.split(".")))<=(4,0,0):
        raise ValueError("Нужна новая версия")
    portable=(home/"portable.flag").exists()
    filename="Bridge-Studio-"+version+("-Portable.zip" if portable else "-Setup.exe")
    def gh(*args):
        return subprocess.run(["gh","release",*args,"--repo","MarkusFarfall/rew"],check=True,capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW,env={**os.environ,"GH_PROMPT_DISABLED":"1"}).stdout
    tag="studio-v"+version
    meta=json.loads(gh("view",tag,"--json","assets,isDraft,isPrerelease"))
    if meta["isDraft"] or meta["isPrerelease"]:raise ValueError("Ожидается стабильный релиз")
    asset=next(a for a in meta["assets"] if a["name"]==filename)
    out=Path(tempfile.mkdtemp(prefix="Studio-"+version+"-",dir=home.parent if portable else None))
    gh("download",tag,"--pattern",filename,"--dir",str(out))
    pkg=out/filename
    if "sha256:"+hashlib.sha256(pkg.read_bytes()).hexdigest()!=asset["digest"]:raise ValueError("Ошибка проверки SHA-256")
    if portable:
        with zipfile.ZipFile(pkg) as z:
            if any(not p.startswith("Bridge Studio/") or ".." in p or ":" in p or "\\" in p for p in z.namelist()):raise ValueError("Неверный архив")
            z.extractall(out)
        target=out/"Bridge Studio"/"Bridge Studio.exe"
        if not target.is_file():raise ValueError("Нет программы")
        shutil.copytree(root,target.parent/"Workspace",symlinks=True)
    else:
        target=pkg
        shutil.copytree(root,out/"Workspace-backup",symlinks=True)
    powershell("Wait-Process -Id ([int]$env:STUDIO_PARENT) -ErrorAction SilentlyContinue; Start-Process -FilePath $env:STUDIO_TARGET -WorkingDirectory (Split-Path -LiteralPath $env:STUDIO_TARGET)",STUDIO_PARENT=str(os.getppid()),STUDIO_TARGET=str(target))
    return str(target)

def diagnostics(path,name,limit=80):
    with closing(sqlite3.connect(path)) as db:
        db.row_factory=sqlite3.Row
        extended=db.execute("SELECT 1 FROM sqlite_master WHERE name='diagnostics'").fetchone()
        extra="d.http,d.reason,d.request_bytes" if extended else "NULL http,NULL reason,NULL request_bytes"
        join="LEFT JOIN diagnostics d ON d.receipt=r.id" if extended else ""
        rows=[dict(r) for r in db.execute(f"""SELECT r.id,r.tool,r.status,r.started/1000000 started,
          round((r.ended-r.started)/1e9,2) seconds,{extra}
          FROM receipts r JOIN runs s ON r.run=s.id {join}
          WHERE s.task=? ORDER BY r.id DESC LIMIT ?""",(name,limit))]
        latest=db.execute("SELECT max(started) FROM runs WHERE task=?",(name,)).fetchone()[0]
        checkpoint=db.execute("SELECT max(ts) FROM revisions WHERE project=? AND json_extract(body,'$.last_update') IS NOT NULL AND json_extract(body,'$.last_update') IS NOT (SELECT json_extract(p.body,'$.last_update') FROM revisions p WHERE p.project=? AND p.rev=revisions.rev-1)",(name,name)).fetchone()[0]
        anchor=checkpoint or latest or 0
        count,errors,unknown=db.execute("""SELECT count(*),sum(r.status='failed'),sum(r.status='unknown')
          FROM receipts r JOIN runs s ON r.run=s.id WHERE s.task=? AND r.started>?""",(name,anchor)).fetchone()
        return dict(since=dict(mark=bool(checkpoint),calls=count,failed=errors or 0,unknown=unknown or 0),started=latest//1000000 if latest else None,calls=rows)

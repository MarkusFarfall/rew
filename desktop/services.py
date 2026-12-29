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
        if name not in ("unity","blender","babylon"): continue
        client=Reader(address,token,name)
        client.ready=False
        try:
            client.list_all("tools")
            def invoke(tool,args):
                res=client.rpc("tools/call",dict(name=tool,arguments=args))
                if res.get("isError"): raise ValueError()
                data=res.get("structuredContent") or {}
                return data.get("data") or data.get("result") or res.get("content")
            if name=="babylon":
                scene=json.loads(invoke("get_active_scene",{})[0]["text"])
                result[name]={k:scene[k] for k in ("name","meshCount","lightCount","materialCount") if k in scene}
            elif name=="unity":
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

def activity_windows(path,name):
    """Reconstruct five-minute windows from local evidence, never change revisions."""
    with closing(sqlite3.connect(path)) as db:
        groups={}
        def group(ts):
            return groups.setdefault(ts//300_000_000_000,dict(at=0,tools={},files=[],failed=0))
        for ts,tool,count,failed in db.execute("""SELECT max(r.started),r.tool,count(*),sum(r.status IN ('failed','unknown'))
              FROM receipts r JOIN runs s ON s.id=r.run WHERE s.task=?
              GROUP BY r.started/300000000000,r.tool ORDER BY max(r.started) DESC LIMIT 100""",(name,)):
            g=group(ts)
            g["at"]=max(g["at"],ts//1000000)
            g["tools"][tool]=count
            g["failed"]+=failed
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='file_observations'").fetchone():
            for file,ts in db.execute("""SELECT path,modified FROM file_observations WHERE task=?
                    AND modified>=(SELECT min(started) FROM runs WHERE task=?) ORDER BY modified DESC LIMIT 64""",(name,name)):
                g=group(ts)
                g["at"]=max(g["at"],ts//1000000)
                g["files"].append(Path(file).name)
        return [groups[k] for k in sorted(groups,reverse=True)[:12]]

def powershell(script,**env):
    subprocess.Popen([str(Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"),"-NoProfile","-NonInteractive","-Command",script],
        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW,env={**os.environ,**env})
SWAP = r"""$ErrorActionPreference='Stop'
$root = ($env:STUDIO_ROOT -replace '^\\\\\?\\','')
$target = ($env:STUDIO_TARGET -replace '^\\\\\?\\','')
$source = Split-Path -LiteralPath $target
$stage = Split-Path -LiteralPath $source
$old = Join-Path $stage 'previous'
$exe = Join-Path $root 'Bridge Studio.exe'
$names = @('binaries','README.md','Bridge Studio.exe')
$installed=@()
$backed=@()
$exitCode=0
if((Split-Path -LiteralPath $stage) -ne $root -or (Split-Path $stage -Leaf) -notlike '.studio-update-*'){exit 2}
foreach($pidToWait in @($env:STUDIO_PARENT,$env:STUDIO_ENGINE)){
  $proc=Get-Process -Id ([int]$pidToWait) -ErrorAction SilentlyContinue
  if($proc -and !$proc.WaitForExit(30000)){exit 3}
}
Start-Sleep -Milliseconds 300
try {
  New-Item -ItemType Directory -Path $old -Force | Out-Null
  foreach($name in $names){
    $from=Join-Path $source $name
    $to=Join-Path $root $name
    if(!(Test-Path -LiteralPath $from)){throw "Missing $name"}
    if(Test-Path -LiteralPath $to){
      Move-Item -LiteralPath $to -Destination $old
      $backed+=$name
    }
    Move-Item -LiteralPath $from -Destination $root
    $installed+=$name
  }
  if(!$env:STUDIO_SWAP_TEST){
    $process=Start-Process -FilePath $exe -WorkingDirectory $root -PassThru
    if($process.WaitForExit(3500)){throw "Startup failed"}
  }
} catch {
  $failure=$_.Exception.Message
  $exitCode=1
  foreach($n in $installed){Move-Item -LiteralPath (Join-Path $root $n) -Destination $source}
  foreach($n in $backed){Move-Item -LiteralPath (Join-Path $old $n) -Destination $root}
  if(!$env:STUDIO_SWAP_TEST){Start-Process -FilePath $exe -WorkingDirectory $root}
  # Reaching here means all original files are back. A failed rollback exits
  # earlier under ErrorActionPreference=Stop, leaving previous/ for recovery.
  $failure | Set-Content -LiteralPath (Join-Path $root 'update-error.txt') -ErrorAction SilentlyContinue
}
# Only remove this exact staging directory. Never sweep previous installations.
if ((Test-Path -LiteralPath $stage) -and !(Get-Item -LiteralPath $stage -Force).LinkType) {
  $data = Get-ChildItem -LiteralPath $stage -Recurse -Force -ErrorAction Stop | Where-Object { $_.LinkType -or $_.Name -in @('Workspace','workspace.path','projects.sqlite3') } | Select-Object -First 1
  if (!$data) { Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue }
}
exit $exitCode
"""
def _plain(p):
    return re.sub(r"^\\\\\?\\", "", str(p))
SETUP = r"""$ErrorActionPreference='Stop'
$homeDir=$env:STUDIO_ROOT
$target=$env:STUDIO_TARGET
foreach($pidToWait in @($env:STUDIO_PARENT,$env:STUDIO_ENGINE)){
  $proc=Get-Process -Id ([int]$pidToWait) -ErrorAction SilentlyContinue
  if($proc -and !$proc.WaitForExit(30000)){exit 3}
}
try {
  $stream=[IO.File]::OpenRead($target)
  $sha=[Security.Cryptography.SHA256]::Create()
  try { $hash=[BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-','') }
  finally { $stream.Dispose(); $sha.Dispose() }
  if($hash -ne $env:STUDIO_HASH){throw 'Installer checksum changed'}
  # NSIS requires /D= as the last argument, without quotes even with spaces.
  $si=New-Object System.Diagnostics.ProcessStartInfo
  $si.UseShellExecute=$false
  $si.FileName=$target
  $si.WorkingDirectory=$homeDir
  $si.Arguments='/P /UPDATE /R /D='+$homeDir
  $installer=[System.Diagnostics.Process]::Start($si)
  $installer.WaitForExit()
  if($installer.ExitCode -ne 0){throw "Setup exit code $($installer.ExitCode)"}
} catch {
  $_.Exception.Message | Set-Content -LiteralPath (Join-Path $homeDir 'update-error.txt')
  exit 1
}
"""

def launch_update(target,home,*,portable=True,digest=""):
    target = Path(_plain(target))
    home = Path(_plain(home))
    if portable:
        if target.parent.parent.parent!=home or not target.parent.parent.name.startswith(".studio-update-"):
            raise ValueError("Обновление должно находиться в папке Studio")
        return powershell(SWAP,STUDIO_TARGET=str(target),STUDIO_ROOT=str(home),STUDIO_PARENT=str(os.getppid()),STUDIO_ENGINE=str(os.getpid()),STUDIO_SWAP_TEST="")
    if (target != home/"StudioCache"/"setup-update.exe" or not home.is_absolute()
            or target.resolve()!=target or not re.fullmatch("sha256:[0-9a-f]{64}",digest)):
        raise ValueError("Проверьте расположение установщика")
    return powershell(SETUP,STUDIO_TARGET=str(target),STUDIO_ROOT=str(home),STUDIO_PARENT=str(os.getppid()),
                      STUDIO_ENGINE=str(os.getpid()),STUDIO_HASH=digest[7:])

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

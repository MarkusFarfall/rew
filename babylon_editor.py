"""Babylon.js Editor 5.5.3. The editor credential never leaves its bundled MCP child."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time

import bridge_proxy as bridge
import babylon_ops

def connector_records(project):
    directory=Path(os.environ["LOCALAPPDATA"])/"Bridge Studio"/"Babylon"
    for path in directory.glob("*.json"):
        try:
            if path.resolve()!=path.absolute() or path.stat().st_size>16384:continue
            info=json.loads(path.read_text("utf8"))
            if (Path(info["project"])==Path(project) and type(info["pid"]) is int
                    and type(info["port"]) is int and 1024<=info["port"]<=65535
                    and re.fullmatch("[a-f0-9]{64}",info["token"])):
                yield path,info
        except (OSError,KeyError,TypeError,ValueError):
            continue


def endpoint(port,project=None):
    # Studio redirects TEMP into its private workspace. Editor uses the desktop user's TEMP.
    roots={Path(os.environ["LOCALAPPDATA"])/"Temp",Path(os.environ["TEMP"])}
    if os.name=="nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,"Environment") as key:
                roots.add(Path(os.path.expandvars(winreg.QueryValueEx(key,"TEMP")[0])))
        except OSError:pass
    app=Path(os.environ["LOCALAPPDATA"])/"Programs"/"BabylonJS Editor"
    exe=app/"BabylonJS Editor.exe"
    module=app/"resources/app.asar.unpacked/build/mcp/index.mjs"
    # Match the live assistant config and a listening editor process from the same installation.
    ps=r'''
    $ids=@(Get-Process -Name 'BabylonJS Editor' | Where-Object Path -eq "$env:LOCALAPPDATA\Programs\BabylonJS Editor\BabylonJS Editor.exe" | Select-Object -ExpandProperty Id)
    Get-NetTCPConnection -LocalAddress 127.0.0.1 -State Listen | Where-Object OwningProcess -in $ids | ForEach-Object {$_.LocalPort; "owner:$($_.LocalPort):$($_.OwningProcess)"}
    $windows=@(Get-Process -Name 'BabylonJS Editor' | Where-Object { $_.Id -in $ids -and $_.MainWindowHandle -ne 0 })
    if ($windows.Count -eq 1) {
        $candidate=$windows[0]
        $children=@(Get-CimInstance Win32_Process -Filter "Name='BabylonJS Editor.exe'" | Where-Object ParentProcessId -eq $candidate.Id | Select-Object -ExpandProperty ProcessId)
        Get-NetTCPConnection -LocalAddress 127.0.0.1 -State Listen | Where-Object { $_.OwningProcess -in $children -or $_.OwningProcess -eq $candidate.Id } | ForEach-Object {
            "window:$($_.LocalPort):$($candidate.Id):$($candidate.MainWindowHandle)"
        }
    }
    Get-CimInstance Win32_Process -Filter "Name='claude.exe'" | Where-Object ParentProcessId -in $ids | ForEach-Object {
        if($_.CommandLine -match '--mcp-config\s+"?[^"]*?babylonjs-editor-assistant\\([a-fA-F0-9-]+)\\mcp.json'){$Matches[1]}
    }
    '''
    active=subprocess.check_output(["powershell.exe","-NoProfile","-Command",ps],
        timeout=35,creationflags=bridge.NO_WINDOW).decode("ascii").splitlines()
    choices={}
    if project:
        for path,info in connector_records(project):
            if f"owner:{info['port']}:{info['pid']}" in active:
                choices[path]=info
        if len(choices)!=1:
            raise ValueError("Open exactly one window of the selected connector project")
        record,info=next(iter(choices.items()))
        choices={f"http://127.0.0.1:{info['port']}":info["token"]}
    for folder in ([] if project else active):
        if not re.fullmatch("[a-fA-F0-9-]{36}",folder):continue
        paths=[root/"babylonjs-editor-assistant"/folder/"mcp.json" for root in roots if root.is_absolute()]
        matches=[p for p in paths if p.is_file() and p.resolve()==p.absolute()]
        if len(matches)!=1:continue
        path=matches[0]
        data=json.loads(path.read_text("utf8"))["mcpServers"]["babylonjs-editor"]["env"]
        url=data["BABYLONJS_EDITOR_MCP_URL"]
        match=re.fullmatch(r"http://127\.0\.0\.1:(\d+)",url)
        if match and match[1] in active and (port is None or port==int(match[1])):
            choices[url]=data["BABYLONJS_EDITOR_MCP_TOKEN"]
    if len(choices)!=1:
        raise SystemExit("Expected one active Babylon Assistant. Use --port if multiple: "+str(list(choices)))
    url,token=next(iter(choices.items()))
    if not token or not exe.is_file() or not module.is_file():raise SystemExit("Editor runtime unavailable")
    # Never run commands supplied by the JSON file.
    env={k:os.environ[k] for k in ("SystemRoot","TEMP","TMP","USERPROFILE","LOCALAPPDATA","APPDATA","PATH") if k in os.environ}
    env.update(ELECTRON_RUN_AS_NODE="1",BABYLONJS_EDITOR_MCP_URL=url,BABYLONJS_EDITOR_MCP_TOKEN=token)
    if project:env["BRIDGE_RECORD"]=str(record)
    for line in active:
        if line.startswith("window:"+url.rsplit(":",1)[1]+":"):
            env["BRIDGE_WINDOW"]=line.split(":",2)[2]
    return [str(exe),str(module)],env



READ=frozenset("""
get_instructions get_scene_hierarchy list_scenes get_active_scene get_scene_settings
get_node get_selected_nodes get_mesh_bounding_info get_camera_post_processes
list_materials list_material_types list_assets get_asset_preview list_particle_assets
list_sound_assets list_animation_groups list_scripts list_attached_scripts
get_editor_api list_agent_scripts get_screenshot inspect_play_scene get_console_logs
""".split())
_lock=threading.Lock()
_link=None
_log_lock=threading.Lock()


def diagnostic(event, **fields):
    # Local metadata only. Never forward exception strings, user payloads or credentials.
    try:
        with _log_lock:
            folder=bridge.LOGS_DIR
            folder.mkdir(parents=True,exist_ok=True)
            dest=folder/"babylon.jsonl"
            if dest.is_symlink():return
            if dest.exists() and dest.stat().st_size>=2*1024*1024:
                dest.replace(folder/"babylon.previous.jsonl")
            with dest.open("a",encoding="utf8") as file:
                print(json.dumps(dict(utc=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
                                      event=event,pid=os.getpid(),**fields)),file=file)
    except (OSError,ValueError,TypeError):
        pass


@contextmanager
def visible_preview(link,enabled):
    # Only the single known window belonging to this Assistant. No activation.
    if not (enabled and getattr(link,"window","") and os.name=="nt"):
        yield
        return
    import ctypes as c
    pid,window=map(int,link.window.split(":"))
    u=c.windll.user32
    hwnd=c.c_void_p(window)
    def owner():
        ident=c.c_ulong()
        u.GetWindowThreadProcessId(hwnd,c.byref(ident))
        return ident.value==pid
    if not owner() or not u.IsIconic(hwnd):
        yield
        return
    # Editor subscribes to onAfterRender only AFTER receiving the call.
    # Restore after subscription, otherwise the only frame can be missed.
    shown=threading.Event()
    def wake():
        if owner() and u.IsIconic(hwnd) and u.ShowWindowAsync(hwnd,4):
            shown.set()
            diagnostic("preview_restore")
    timer=threading.Timer(.85,wake)
    timer.daemon=True
    timer.start()
    try:
        yield
    finally:
        timer.cancel()
        timer.join()
        if shown.is_set() and owner() and u.GetForegroundWindow()!=window:
            u.ShowWindowAsync(hwnd,7)


class Link:
    def __init__(self,mode,port,project=None):
        start=time.monotonic()
        diagnostic("discover",mode=mode,port=port or "auto")
        cmd,env=endpoint(port,project) if project else endpoint(port)
        self.record=env.pop("BRIDGE_RECORD",None)
        self.project=project
        diagnostic("transport",kind="connector" if project else "assistant")
        diagnostic("found",port=int(env["BABYLONJS_EDITOR_MCP_URL"].rsplit(":",1)[1]),
                   ms=round(1000*(time.monotonic()-start)))
        self.window=env.pop("BRIDGE_WINDOW","")
        self.names=READ
        self.mode=mode
        self.adapter=bridge.StdioMCPServer(cmd,{},'127.0.0.1',0,'')
        child=subprocess.Popen(cmd,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL,creationflags=bridge.NO_WINDOW)
        self.adapter.response_timeout=360
        self.adapter.proc=child
        bridge.CHILDREN.append(child)
        threading.Thread(target=self.adapter._reader,daemon=True).start()
        try:
            self.hello=self.request("initialize",dict(protocolVersion="2025-06-18",capabilities={},
                                 clientInfo=dict(name="Bridge Studio",version="1")))
            self.adapter.send(dict(jsonrpc="2.0",method="notifications/initialized"))
            diagnostic("ready",ms=round(1000*(time.monotonic()-start)))
        except Exception:
            child.terminate()
            raise

    def request(self,method,params):
        reply=self.adapter.send(dict(jsonrpc="2.0",id=1,method=method,params=params))
        if "error" in reply: raise ValueError("Babylon request failed")
        return reply["result"]

    def handle(self,msg):
        method=msg.get("method")
        params=msg.get("params",{})
        if method=="initialize":
            return dict(self.hello,capabilities={"tools":{}})
        if method=="notifications/initialized" or method=="ping":return {}
        if method=="tools/list":
            result=self.request(method,params)
            if getattr(self,"record",None):
                for tool in result["tools"]:
                    if tool["name"]=="save_scene":
                        tool["description"]="Only with permission. Requests native editor confirmation. pending is NOT saved. Inspect get_active_scene.saveRequest later, never wait or resubmit automatically."
            self.names=frozenset(t["name"] for t in result["tools"])
            if self.mode=="read":
                result["tools"]=[t for t in result["tools"] if t["name"] in READ]
            return result
        if method!="tools/call": raise PermissionError()
        name=params.get("name")
        if self.mode!="edit" and name not in READ: raise PermissionError()
        try:
            if name=="import_asset" and getattr(self,"project",None):
                args=dict(params.get("arguments",{}))
                if args.get("bridgeProject") and Path(args["bridgeProject"]).resolve()!=Path(self.project).parent.resolve():
                    raise babylon_ops.Refused("Import project differs from the pinned Studio project.")
                if not args.get("bridgeProject") and Path(args.get("sourcePath","")).is_absolute():
                    args["bridgeProject"]=str(Path(self.project).parent)
                params=dict(params,arguments=args)
            return babylon_ops.guarded(self.request,params)
        except babylon_ops.Refused as exc:
            return dict(isError=True,content=[dict(type="text",text=str(exc))])


def forward(handler,body):
    global _link
    mode=handler.cfg.get("babylon_mode","off")
    if mode not in ("read","edit"):
        return handler._json(403,{"error":"Enable Babylon in Studio and restart bridge"})
    queued=time.monotonic()
    if not _lock.acquire(timeout=45 if handler.headers.get("X-Bridge-Run") else 1):
        diagnostic("busy",ms=round((time.monotonic()-queued)*1000))
        return handler._json(409,{"error":"Babylon busy"})
    receipt=trace=None
    observer=getattr(handler,"observer",None)
    started=time.monotonic()
    code,raw=503,b""
    tool,stage,outcome="rpc","parse","failed"
    wait_ms=round((started-queued)*1000)
    try:
        msg=json.loads(body)
        stage="connect"
        project=handler.cfg.get("babylon_project") or None
        if _link and getattr(_link,"record",None) and (not Path(_link.record).exists() or _link.adapter.proc.poll() is not None):
            if _link.adapter.proc.poll() is None:_link.adapter.proc.terminate()
            _link=None
        if _link is None:
            _link=Link(mode,None,project) if project else Link(mode,handler.cfg.get("babylon_port") or None)
        if project!=getattr(_link,"project",None):raise RuntimeError("Project changed")
        if _link.mode!=mode or _link.adapter.proc.poll() is not None:
            raise RuntimeError("Reconnect editor")
        method=msg.get("method")
        if method=="tools/call":
            name=msg.get("params",{}).get("name")
            tool=name if name in _link.names else "unknown"
        elif method in ("initialize","notifications/initialized","tools/list","ping"):
            tool=method
        stage="session"
        import sessions
        run=handler.headers.get("X-Bridge-Run")
        if run:receipt=sessions.record(handler.server.journal,run,"babylon",body)
        if observer:trace=observer.begin(handler,"babylon",body)
        try:
            stage="editor"
            if method=="tools/call":
                diagnostic("start",tool=tool,receipt=receipt,mode=mode,wait_ms=wait_ms)
            wake=handler.cfg.get("babylon_restore") is True and method=="tools/call" and name in ({"play_scene","simulate_input"} if project else babylon_ops.SLOW)
            with visible_preview(_link,wake):
                result=_link.handle(msg)
            outcome="tool_error" if result.get("isError") else "ok"
            response=dict(jsonrpc="2.0",id=msg.get("id"),result=result)
            raw=json.dumps(response).encode()
            code=200
        except PermissionError:
            outcome="denied"
            code,response=403,{"error":"Babylon action not allowed in current mode"}
        except Exception as exc:
            outcome=type(exc).__name__
            code,response=502,{"error":"Inspect Babylon before retrying. Restart bridge if Assistant changed."}
    except (Exception,SystemExit) as exc:
        outcome=type(exc).__name__
        response={"error":"Open the selected Babylon project with Studio Connector, then retry." if handler.cfg.get("babylon_project") else "Check active Babylon Assistant and session. Restart bridge if the window changed."}
    finally:
        _lock.release()
        diagnostic("finish",tool=tool,stage=stage,outcome=outcome,http=code,receipt=receipt,
                   ms=round((time.monotonic()-started)*1000),wait_ms=wait_ms,
                   source="agent" if receipt else "studio_or_unbound",
                   request_bytes=len(body or b""),response_bytes=len(raw))
        if receipt:
            try:sessions.settle(handler.server.journal,receipt,raw,code,bool(raw),"transport" if code==502 else "")
            except Exception:bridge.log("Babylon receipt unavailable")
        if trace:observer.finish(trace,raw[:262145],code,time.monotonic()-started,len(raw)<=262144)
    return handler._json(code,response)

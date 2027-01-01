"""Local Studio Web projects. Grants are created by the desktop, never by /work."""
from contextlib import closing, contextmanager
import base64
import functools
import hashlib
import http.server
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

SAFE = set("html css js jsx ts tsx mjs json glsl frag vert md txt svg png jpg jpeg webp avif ico glb gltf bin ktx2 hdr exr wasm woff woff2 mp3 ogg wav webm mp4".split())
TEXT = set("html css js jsx ts tsx mjs json glsl frag vert md txt svg".split())
DENY = re.compile(r"^(node_modules|vendor|workspace|windows|system32|target|secrets?|credentials?|private|con|prn|aux|nul|com[0-9]|lpt[0-9])(\.|$)",re.I)
LIMIT = 128 * 1024 * 1024
CHUNK = 120000
LOCK = threading.RLock()
SERVERS = {}
HERE = Path(getattr(sys,"_MEIPASS",Path(__file__).parent/"desktop"))


def require(test,message):
    if not test:
        raise ValueError(message)


def identifier(value):
    require(isinstance(value,str) and re.fullmatch(r"[\w-]{1,80}",value),"Invalid ID")
    return value


def plain(p):
    return not (p.is_symlink() or getattr(p.lstat(),"st_file_attributes",0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def project(root,workspace):
    p=Path(root)
    require(p.is_absolute() and not str(p).startswith(("\\\\","//")) and p.parent!=p,"Choose a dedicated local project")
    require(p.is_dir() and plain(p) and p.resolve()==p,"Folder missing or redirected")
    require(not workspace.is_relative_to(p) and (not p.is_relative_to(workspace) or p.is_relative_to(workspace/"Projects") and p!=workspace/"Projects"),"Choose a project, not Studio data")
    return p


def resolve(root,name,types=SAFE):
    require(isinstance(name,str) and 0<len(name)<360 and not re.search(r'[:\\*?"<>|~\x00-\x1f]',name),"Invalid relative file")
    p=root
    for part in name.split("/"):
        require(part and not part.startswith(".") and part==part.strip(" .") and not DENY.match(part),"Private or invalid path")
        p=p/part
        if p.exists() or p.is_symlink():
            require(plain(p),"Linked file")
    require(p.suffix.lower()[1:] in types and p.resolve()==p and p.is_relative_to(root),"Unsupported or redirected path")
    if p.exists():
        require(p.is_file() and p.stat().st_nlink==1,"Not a regular project file")
    return p


def sha(p):
    if not p.exists():
        return None
    require(p.stat().st_size<=LIMIT,"File exceeds 128 MiB")
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def replace(p,data,expected):
    p.parent.mkdir(exist_ok=True,parents=True)
    tmp=p.with_name(".studio-"+secrets.token_hex(12))
    try:
        with tmp.open("xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        require(sha(p)==expected,"Conflict: file changed during write")
        if expected is None:
            os.link(tmp,p)
        else:
            os.replace(tmp,p)
    finally:
        tmp.unlink(missing_ok=True)


def inventory(root):
    items=[]
    for path,dirs,files in os.walk(root):
        dirs[:]=sorted(d for d in dirs if not d.startswith(".") and not DENY.match(d) and plain(Path(path)/d))
        for name in sorted(files):
            rel=(Path(path)/name).relative_to(root).as_posix()
            try:
                p=resolve(root,rel)
                items.append(dict(path=rel,bytes=p.stat().st_size))
            except (OSError,ValueError):
                continue
            if len(items)>=400:
                break
        if len(items)>=400:
            break
    pkg={}
    try:
        p=resolve(root,"package.json")
        if p.stat().st_size<1000000:
            pkg=json.loads(p.read_text("utf-8-sig"))
    except (OSError,ValueError):
        pass
    deps={**(pkg.get("dependencies") or {}),**(pkg.get("devDependencies") or {})}
    stack=[k for k in ("vite","react","next","three","@react-three/fiber","@react-three/drei","@dimforge/rapier3d") if k in deps]
    if (root/"lib"/"three.module.js").exists() and "three" not in stack:
        stack.append("three")
    return dict(files=items,truncated=len(items)>=400,stack=stack or ["HTML"],scripts=[k for k in ("dev","start","build","preview","test") if k in pkg.get("scripts",{})],modules=(root/"node_modules").is_dir())


def server_identity(url):
    """Pin the listening process for configured dev servers on Windows."""
    if not url or os.name!="nt":
        return None
    import ctypes, socket, struct
    port=urllib.parse.urlsplit(address(url)).port
    api=ctypes.WinDLL("iphlpapi").GetExtendedTcpTable
    owners=set()
    for family,step,offset in ((socket.AF_INET,24,8),(socket.AF_INET6,56,20)):
        size=ctypes.c_ulong(0)
        api(None,ctypes.byref(size),False,int(family),3,0)
        buf=ctypes.create_string_buffer(size.value)
        require(not api(buf,ctypes.byref(size),False,int(family),3,0),"Невозможно проверить процесс сервера")
        for n in range(struct.unpack_from("<I",buf)[0]):
            pos=4+n*step
            if struct.unpack_from(">H",buf,pos+offset)[0]==port:
                owners.add(struct.unpack_from("<I",buf,pos+step-4)[0])
    require(len(owners)==1,"Запустите один локальный сервер на выбранном порту")
    return owners.pop()


def address(url):
    if url:
        require(re.fullmatch(r"http://(127\.0\.0\.1|localhost):[1-9][0-9]{3,4}/?",url) and 1024<=urllib.parse.urlsplit(url).port<=65535,"Нужен адрес http://localhost:5173 без пути")
    return url.rstrip("/")


class Static(http.server.BaseHTTPRequestHandler):
    def log_message(self,*_):
        pass

    def do_GET(self):
        try:
            require(self.headers.get("Host")==self.server.host,"Wrong host")
            route=urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
            rel=route[1:] or "index.html"
            if getattr(self.server,"spa",False) and not Path(rel).suffix and "text/html" in self.headers.get("Accept",""):rel="index.html"
            p=resolve(self.server.root,rel)
            require(p.stat().st_size<=LIMIT,"Large file")
            with p.open("rb") as f:
                if hasattr(self.server,"watched"):
                    with self.server.watch_lock:
                        if len(self.server.watched)<512:
                            self.server.watched.setdefault(rel,os.fstat(f.fileno()).st_mtime_ns)
                self.send_response(200)
                self.send_header("Content-Type",{"js":"text/javascript","mjs":"text/javascript","glb":"model/gltf-binary"}.get(p.suffix[1:],mimetypes.guess_type(p.name)[0] or "application/octet-stream"))
                self.send_header("Cache-Control","no-store")
                self.send_header("X-Content-Type-Options","nosniff")
                self.end_headers()
                shutil.copyfileobj(f,self.wfile)
        except (OSError,ValueError):
            self.send_error(404)


class PreviewServer(http.server.ThreadingHTTPServer):
    # Chromium can connect for an entire ES module graph before accept() runs.
    request_queue_size = 128


def start(root):
    require(resolve(root,"index.html").is_file(),"Нет index.html. Для Vite запустите dev-сервер или выберите готовую сборку.")
    server=PreviewServer(("127.0.0.1",0),Static)
    server.root=root
    server.host="127.0.0.1:"+str(server.server_port)
    threading.Thread(target=server.serve_forever,args=(.1,),daemon=True).start()
    return server


def stop(server):
    if server:
        server.shutdown()
        server.server_close()


def capture(root,cfg,params,output,*,expected=None):
    require(shutil.which("node"),"Для проверки установите Node.js 22 и Microsoft Edge")
    url=address(cfg.get("url",""))
    require(not params.get("dist"),"Use build: JOB_ID to verify an isolated production build")
    if url and cfg.get("server"):
        require(server_identity(url)==cfg["server"],"Сервер сменился. Привяжите проект заново.")
    server=None if url else start(root)
    if server:server.spa=cfg.get("spa",False)
    try:
        q={k:v for k,v in params.items() if k in ("path","selector","width","height","steps")}
        if url and cfg.get("server"):
            require(server_identity(url)==cfg["server"],"Server owner changed")
        if expected:q["expectedGLB"]=expected
        q.update(staticPreview=server is not None,starter=(root/"studio-scene.mjs").is_file() and (root/"model.json").is_file(),output=str(output),url=url or "http://"+server.host,interactive=cfg.get("input") is True)
        env={k:v for k,v in os.environ.items() if k.upper() in {"SYSTEMROOT","PATH","PROGRAMFILES","PROGRAMFILES(X86)","LOCALAPPDATA","USERPROFILE","WINDIR","COMSPEC"}}
        # Chromium appends a large profile tree. Avoid the two 64-character job path components.
        base=next((p for p in output.parents if p.name=="WebStudio"),output.parent)
        require(plain(base),"Browser storage unavailable")
        with tempfile.TemporaryDirectory(dir=base,prefix="edge-",ignore_cleanup_errors=True) as temp:
            env["TEMP"]=env["TMP"]=temp
            proc=subprocess.run([shutil.which("node"),str(HERE/"web_probe.cjs")],cwd=HERE,input=json.dumps(q).encode(),capture_output=True,
                                env=env,timeout=65,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        require(proc.stdout,"Edge не запустился. Проверьте установку Node.js и Playwright Core.")
        result=json.loads(proc.stdout)
        require(not result.get("error"),result.get("error"))
        require(result.get("sha256")==sha(output),"Invalid screenshot")
        if url and cfg.get("server"):require(server_identity(url)==cfg["server"],"Server changed during capture")
        return result
    finally:
        stop(server)


@contextmanager
def registry(workspace):
    folder=workspace/"WebStudio"
    folder.mkdir(exist_ok=True)
    require(plain(folder),"WebStudio storage is redirected")
    with closing(sqlite3.connect(folder/"registry.db",timeout=8)) as db, db:
        db.row_factory=sqlite3.Row
        db.execute("CREATE TABLE IF NOT EXISTS grants(task TEXT PRIMARY KEY, cfg TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS webjobs(task TEXT,id TEXT,hash TEXT,state TEXT,answer TEXT,ts INTEGER,PRIMARY KEY(task,id))")
        db.execute("CREATE TABLE IF NOT EXISTS workers(task TEXT,id TEXT,root TEXT,pid INTEGER,kind TEXT,PRIMARY KEY(task,id))")
        db.execute("CREATE TABLE IF NOT EXISTS binding(task TEXT PRIMARY KEY,root TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS model_links(task TEXT,path TEXT,blend TEXT,src TEXT,asset TEXT,PRIMARY KEY(task,path))")
        db.execute("CREATE TABLE IF NOT EXISTS server_queue(task TEXT,id TEXT,run TEXT,verb TEXT,PRIMARY KEY(task,id))")
        yield db


def grant(workspace,task,options,spec):
    require(spec.get("history") and spec.get("mode")!="audit","Для Web включите историю. Для просмотра выберите доступ «Чтение».")
    root=project(options["root"],workspace)
    cfg=dict(root=str(root),url=address(options.get("url","")),edit=options.get("edit") is True and spec.get("save") is True,input=options.get("input") is True,build=options.get("build") is True and spec.get("save") is True)
    if options.get("environment") is True:
        require(cfg["edit"] and cfg["build"] and (spec.get("webProject") or {}).get("environment") is True,
                "Environment access requires an explicit desktop grant")
        cfg["environment"]=True
        if options.get("commands") is True:
            require(spec["webProject"].get("commands") is True,"Confirm project commands in Studio")
            cfg["commands"]=True
    cfg["server"]=server_identity(cfg["url"])
    if (spec.get("webProject") or {}).get("blender"):cfg["blender"]=True
    with LOCK,registry(workspace) as db:
        db.execute("INSERT OR IGNORE INTO binding VALUES(?,?)",(identifier(task),str(root)))
        require(Path(db.execute("SELECT root FROM binding WHERE task=?",(task,)).fetchone()[0])==root,"Нужна исходная папка задачи")
        db.execute("INSERT OR IGNORE INTO grants VALUES(?,?)",(identifier(task),json.dumps(cfg)))
        require(config(db,task)==cfg,"Настройки изменились. Создайте отдельное задание.")


def config(db,task):
    row=db.execute("SELECT cfg FROM grants WHERE task=?",(task,)).fetchone()
    require(row,"No Web grant. Attach a Web project in Studio.")
    return json.loads(row[0])


def owner(path,run):
    with closing(sqlite3.connect(path)) as db:
        row=db.execute("""SELECT task FROM runs r WHERE id=? AND id=(
          SELECT id FROM runs WHERE task=r.task ORDER BY started DESC,rowid DESC LIMIT 1)
          AND (SELECT state FROM revisions WHERE project=r.task ORDER BY rev DESC LIMIT 1)='active'""",(identifier(run),)).fetchone()
        require(row,"Resume the latest active task")
        return identifier(row[0])


def timeline(db,task,limit=40):
    rows=db.execute("""SELECT j.*,w.kind FROM webjobs j LEFT JOIN workers w USING(task,id)
        WHERE j.task=? ORDER BY j.ts DESC,j.rowid DESC LIMIT ?""",(task,limit))
    out=[]
    for row in rows:
        result=json.loads(row["answer"]) or {}
        out.append(dict(id=row["id"],kind=row["kind"],state=row["state"],ts=row["ts"],
            files=[f["path"] for f in result.get("files",[]) if isinstance(f,dict) and "path" in f],
            viewport=result.get("viewport"),shot=bool(result.get("sha256") and result.get("viewport")),
            ok=result.get("ok"),failures=[i["kind"] for i in result.get("issues",[])[:5]],
            original=result.get("original"),error=result.get("error",""),restored=result.get("restored"),conflicts=result.get("conflicts",[])))
    return out


def project_action(workspace,q):
    task=identifier(q["id"])
    op=q["op"]
    with registry(workspace) as db:
        cfg=config(db,task)
        root=project(cfg["root"],workspace)
        if op=="timeline":
            return timeline(db,task,100)
        job=identifier(q["job"])
        folder=check_folder(workspace,task,job)
        require(folder.resolve()==folder and plain(folder),"Недоступна папка операции")
        row=db.execute("""SELECT j.answer,w.kind FROM webjobs j JOIN workers w USING(task,id)
            WHERE j.task=? AND j.id=? AND j.state='done' AND w.root=?""",(task,job,str(root))).fetchone()
        require(row,"Операция не найдена в этой задаче")
        data=json.loads(row["answer"])
        if op=="snapshot":
            image=folder/"page.png"
            require(row["kind"] in ("check","trial") and plain(image) and image.stat().st_nlink==1 and
                    image.stat().st_size<=12*1024*1024,"Снимок недоступен или слишком большой")
            raw=image.read_bytes()
            require(hashlib.sha256(raw).hexdigest()==data["sha256"],"Снимок изменился")
            return dict(image=base64.b64encode(raw).decode(),report=data)
        require(op=="undo" and cfg["edit"] and row["kind"] in ("apply","trial"),"Откат недоступен")
        db.execute("BEGIN IMMEDIATE")
        recover_jobs(db,workspace,root)
        require(config(db,task)==cfg,"Права доступа изменились")
        require(not db.execute("SELECT 1 FROM webjobs JOIN workers USING(task,id) WHERE state='running' AND root=?",(str(root),)).fetchone(),"Дождитесь завершения текущей операции")
        manifest=folder/"manifest.json"
        require(plain(manifest) and json.loads(manifest.read_text("utf8"))==data["files"],"Список файлов изменился")
        for i,f in enumerate(data["files"]):
            require(sha(resolve(root,f["path"]))==f["after"],"Откат отменён. Файл уже изменён: "+f["path"])
            if f["before"]:
                backup=folder/str(i)
                require(plain(backup) and sha(backup)==f["before"],"Повреждена резервная копия")
        jid="undo-"+secrets.token_hex(8)
        db.execute("INSERT INTO workers VALUES(?,?,?,?,?)",(task,jid,str(root),os.getpid(),"restore"))
        db.execute("INSERT INTO webjobs VALUES(?,?,?,'running','null',?)",(task,jid,"desktop",time.time()))
    try:
        result=restore(root,folder)
        result["original"]=job
    except Exception:
        with registry(workspace) as db:
            db.execute("UPDATE webjobs SET state='unknown' WHERE task=? AND id=?",(task,jid))
        raise ValueError("Откат прерван. Проверьте файлы перед продолжением.")
    with registry(workspace) as db:
        db.execute("UPDATE webjobs SET state='done',answer=? WHERE task=? AND id=?",(json.dumps(result),task,jid))
    return result


def live_status(workspace,root,q):
    """Only return a loopback address. Distinguish borrowed ports from Studio processes."""
    import web_runtime as runtime
    url=address(q.get("url",""))
    owner=None
    if q.get("id"):
        with registry(workspace) as db:
            cfg=config(db,identifier(q["id"]))
        require(Path(cfg["root"])==root,"Папка задачи изменилась")
        url,owner=address(cfg["url"]),cfg.get("server")
    with runtime.guard:
        managed=runtime.managed.get((root,False))
        if managed and managed[0].p.poll() is None:
            proc,info=managed
            pid=server_identity(info["url"])
            require(proc.owns(pid),"Сервер проекта сменился")
            return dict(kind=info["kind"],url=info["url"],owned=True,server=pid,
                        needsBind=bool(q.get("id") and (url!=info["url"] or owner!=pid)))
    with LOCK:
        static=SERVERS.get(str(root))
    if static:
        with static.watch_lock:
            for rel,stamp in list(static.watched.items()):
                try:
                    current=resolve(root,rel).stat().st_mtime_ns
                except (ValueError,OSError):
                    current=None
                if current!=stamp:
                    static.generation+=1
                    static.watched[rel]=current
        return dict(kind="static",url="http://"+static.host,owned=True,generation=static.generation)
    if url:
        try:
            pid=server_identity(url)
            if not owner or owner==pid:
                return dict(kind="external",url=url,owned=False,server=pid)
        except ValueError:
            pass
    info=inventory(root)
    kinds=info["stack"]
    kind=next((k for k in ("next","vite") if k in kinds),"static")
    return dict(kind=kind,url="",owned=False,offline=bool(url),modules=info["modules"])


def close_static(root=None):
    with LOCK:
        keys=list(SERVERS) if root is None else [str(root)]
        servers=[SERVERS.pop(key,None) for key in keys]
    for server in servers:
        stop(server)


def desktop(workspace,q):
    op=q["op"]
    if op in ("timeline","snapshot","undo"):
        return project_action(workspace,q)
    if op=="clone":
        import web_git
        root=workspace/"Projects"/("Repo-"+secrets.token_hex(5))
        root.parent.mkdir(exist_ok=True)
        git_info=web_git.clone(root.parent,q["url"],root,q.get("branch",""))
        (workspace/"WebStudio").mkdir(exist_ok=True)
        (workspace/"WebStudio"/(root.name+".origin")).write_text(q["url"],encoding="utf8")
        return dict(root=str(root),branch=git_info["branch"],**inventory(root))
    if op=="grants":
        with registry(workspace) as db:
            return [dict(id=row[0],**json.loads(row[1])) for row in db.execute("SELECT task,cfg FROM grants ORDER BY rowid DESC")]
    if op=="activity":
        with registry(workspace) as db:
            task=identifier(q["id"])
            config(db,task)
            results=[]
            for r in db.execute("SELECT * FROM webjobs WHERE task=? ORDER BY ts DESC LIMIT 12",(task,)):
                data=json.loads(r["answer"]) or {}
                count=len(data.get("issues",[]))
                status="Прервано · проверьте файлы" if r["state"]=="unknown" else "Не подтверждено" if r["state"]=="running" and time.time()-r["ts"]>240 else "В работе" if r["state"]=="running" else "Ошибка" if r["state"]=="error" else "Конфликт" if data.get("conflicts") else "Нужна проверка" if data.get("ok") is False else "Готово"
                results.append(dict(id=r["id"],status=status,issues=count,files=len(data.get("files",[])),ts=r["ts"]))
            return results
    if op=="revoke":
        with LOCK,registry(workspace) as db:
            db.execute("DELETE FROM grants WHERE task=?",(identifier(q["id"]),))
        return True
    if op in ("new","three","vite","empty"):
        root=workspace/"Projects"/("Web-"+secrets.token_hex(5))
        root.parent.mkdir(exist_ok=True)
        require(plain(root.parent),"Projects недоступна")
        root.mkdir()
        if op=="empty":return dict(root=str(root),**inventory(root))
        if op=="three":
            return starter(root)
        if op=="vite":
            for name in ("package.json","package-lock.json"):
                shutil.copyfile(HERE/"vite-starter"/name,root/name)
        (root/"index.html").write_text('<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Web</title><main id="app"></main><script type="module" src="./main.js"></script></html>',encoding="utf8")
        (root/"main.js").write_text('document.querySelector("#app").textContent = "Проект готов к работе"\\n'.replace("\\n","\n"),encoding="utf8")
    else:
        root=project(q["root"],workspace)
    if op in ("liveStatus","liveBrowser","liveStop"):
        state=live_status(workspace,root,q)
        if op=="liveStatus":
            return state
        require(state["url"] and state["url"]==q["expected"] and state.get("server")==q.get("server"),
                "Адрес изменился. Проверьте сервер.")
        if op=="liveStop":
            require(state["owned"],"Внешний сервер можно остановить только в его приложении")
            if state["kind"]=="static":
                close_static(root)
            else:
                import web_runtime
                web_runtime.shutdown(root)
            return True
        route=q.get("path","/")
        require(isinstance(route,str) and route.startswith("/") and not route.startswith("//")
                and not re.search(r"[\\\x00-\x1f]",route),"Проверьте путь страницы")
        os.startfile(state["url"]+route)
        return True
    if op in ("install","launch","halt","rebind","develop","bundle"):
        import web_runtime as runtime
        if op=="halt":
            runtime.shutdown(root)
            return True
        if op=="rebind":return runtime.rebind(workspace,root,identifier(q["id"]),address(q["url"]))
        require(q.get("trusted") is True,"Разрешите выполнение кода проекта")
        if op=="bundle":
            folder=workspace/"WebStudio"/"builds"/secrets.token_hex(10)
            folder.mkdir(parents=True)
            result=fresh_build(root,folder)
            if result["ok"]:
                result["output"]=str(folder/"dist" if result["kind"]=="vite" else root/".next")
            return result
        if op=="develop" and not (root/"node_modules").exists():
            result=runtime.install(root,workspace)
            require(result["ok"],result.get("diagnosis") or "npm ci завершился с ошибкой")
        return runtime.install(root,workspace) if op=="install" else runtime.launch(root,workspace)
    if op in ("git","push","commit","stage"):
        import web_git
        if op=="git":return web_git.inspect(root)
        require(root.parent==workspace/"Projects" and re.fullmatch("Repo-[0-9a-f]{10}",root.name),"Push доступен только для копии Studio")
        url=(workspace/"WebStudio"/(root.name+".origin")).read_text("utf8")
        if op=="stage":return web_git.stage(root,q["branch"],q["head"],q["files"])
        if op=="commit":
            require(q.get("tree"),"Обновите статус Git")
            return web_git.commit(root,q["branch"],q["head"],q["message"],q["tree"])
        return web_git.publish(root,url,q["branch"],q["head"])
    if op=="preview":
        folder=workspace/"WebStudio"/"previews"
        folder.mkdir(exist_ok=True,parents=True)
        output=folder/(secrets.token_hex(10)+".png")
        try:
            report=capture(root,dict(url=q.get("url","")),{"width":q.get("width",1280),"height":q.get("height",800),"path":q.get("path") or "/"},output)
            return dict(report=report,image=base64.b64encode(output.read_bytes()).decode())
        finally:
            output.unlink(missing_ok=True)
    key=str(root)
    if op=="stop":
        close_static(root)
        return True
    if op=="start":
        with LOCK:
            if key not in SERVERS:
                server=start(root)
                server.watched={}
                server.watch_lock=threading.Lock()
                server.generation=0
                SERVERS[key]=server
            return "http://"+SERVERS[key].host
    return dict(root=key,**inventory(root))


def glb(p):
    import struct
    size=p.stat().st_size
    with p.open("rb") as f:
        header=f.read(20)
        require(len(header)==20 and header[:4]==b"glTF","Expected GLB, check LFS pointer")
        version,total,n,kind=struct.unpack("<4I",header[4:])
        require(version==2 and total==size and kind==0x4e4f534a and n<16000000 and n%4==0,"Invalid GLB header")
        data=json.loads(f.read(n))
        require(data.get("asset",{}).get("version")=="2.0","Expected glTF 2.0")
        if data.get("buffers"):
            chunk=f.read(8)
            require(len(chunk)==8,"GLB binary data missing")
            length,kind=struct.unpack("<II",chunk)
            require(kind==0x004e4942 and length+f.tell()==size and length>=data["buffers"][0]["byteLength"],"Invalid GLB buffer")
    import web_runtime as runtime
    require(size<=LIMIT,"GLB exceeds 128 MiB")
    res=subprocess.run([runtime.node(),str(HERE/"web_validate.cjs"),str(p)],env=runtime.environment(p.parent),
                       timeout=50,capture_output=True,creationflags=runtime.CREATE)
    require(res.returncode==0,"Cannot validate GLB with Khronos Validator")
    report=json.loads(res.stdout)
    return {"validator":report,**{key:[str(o.get("name",""))[:120] for o in data.get(key,[])[:160]] for key in ("nodes","materials","animations")},
            "meshes":len(data.get("meshes",[])),"extensions":data.get("extensionsRequired",[]),
            "external":sum("uri" in v for k in ("buffers","images") for v in data.get(k,[]))}


def mutate(root,folder,params,workspace,check_owner):
    changes=params["files"]
    require(isinstance(changes,list) and 1<=len(changes)<=32,"Expected 1–32 files")
    plans=[]
    seen=set()
    for c in changes:
        p=resolve(root,c["path"],SAFE if "asset" in c else TEXT)
        before=sha(p)
        require(p not in seen and "before" in c and c["before"]==before,"Duplicate or stale file: "+c["path"])
        seen.add(p)
        if "asset" in c:
            require(plain(workspace/"exchange"),"Linked exchange")
            src=resolve(workspace/"exchange",c["asset"],SAFE-TEXT)
            require(src.suffix.lower()==p.suffix.lower() and src.is_file() and sha(src)==c.get("sha256"),"Asset missing or changed")
            if src.suffix.lower()==".glb":
                check=glb(src)
                require(not check["validator"]["numErrors"],"Invalid GLB: "+str(check["validator"]["diagnostics"][:2]))
            data=src.read_bytes()
            require(hashlib.sha256(data).hexdigest()==c["sha256"],"Asset changed")
        else:
            data=c["text"].encode()
        require(sum(len(r[-1]) for r in plans)+len(data)<=LIMIT,"Batch exceeds 128 MiB")
        plans.append((p,dict(path=c["path"],before=before,after=hashlib.sha256(data).hexdigest()),data))
    meta=[r[1] for r in plans]
    for i,(p,m,_) in enumerate(plans):
        if m["before"]:
            backup=folder/str(i)
            shutil.copyfile(p,backup)
            require(sha(backup)==m["before"],"Backup conflict")
    replace(folder/"manifest.json",json.dumps(meta).encode(),None)
    try:
        for p,m,data in plans:
            check_owner()
            require(resolve(root,m["path"])==p,"Changed path")
            replace(p,data,m["before"])
    except Exception:
        restore(root,folder)
        raise
    return dict(files=meta,verified=False)


def restore(root,folder):
    meta=json.loads((folder/"manifest.json").read_text("utf8"))
    conflicts=[]
    for i,m in reversed(list(enumerate(meta))):
        p=resolve(root,m["path"])
        current=sha(p)
        if current==m["before"]:
            continue
        if current!=m["after"]:
            conflicts.append(m["path"])
        elif m["before"] is None:
            p.unlink()
        else:
            require(sha(folder/str(i))==m["before"],"Backup damaged")
            replace(p,(folder/str(i)).read_bytes(),current)
    return dict(restored=not conflicts,conflicts=conflicts)


def diagnosis(action,result):
    """Classify by observable signals, without copying logs or source into advice."""
    if result.get("conflicts") or result.get("restored") is False:
        return dict(category="conflict",next="Preserve external edits. Compare current hashes with the backup before merging.")
    if result.get("interrupted"):
        return dict(category="interrupted",next="Read status and current file hashes before deciding whether to retry.")
    issues=str(result.get("issues",[]))[:4000].lower()
    if action=="link" or "stale export" in issues or "glb" in str(result.get("error","")).lower():
        return dict(category="export",next="Compare the source, exported GLB and served bytes before re-exporting.")
    if action in ("build","deps","exec","run"):
        return dict(category="build",next="Inspect the first failing command and its dependencies before rebuilding.")
    if "transform drift" in issues:
        return dict(category="three.transform",next="Compare local transforms before and after reset. Repeat the same interaction.")
    if action in ("check","trial"):
        return dict(category="browser",next="Inspect the first failing step, console and network at the same viewport.")
    return dict(category="workspace",next="Check permissions, source hashes and free space before retrying.")


def trial(root,folder,params,workspace,current,cfg,task):
    """One speculative batch. An interrupted worker is rolled back by recover_jobs."""
    check=params.get("check")
    require(isinstance(check,dict) and check.get("steps") and not check.get("build"),"Supply a live check with assertions")
    require(any(s.get("op") in ("fits","visible","hidden","scene","text","state","range","apart")
                for s in check["steps"]),"Missing observable assertion")
    models=[f for f in params["files"] if f["path"].lower().endswith(".glb")]
    if models:
        require(len(models)==1 and any(s.get("op")=="scene" and s.get("meshes") and s.get("object")
                and not s.get("absent") for s in check["steps"]),"Assert a named mesh scene")
        check=dict(check,expectedGLB=models[0]["sha256"])
    with LOCK:
        current()
        batch=mutate(root,folder,params,workspace,current)
    result=dict(files=batch["files"],ok=False)
    try:
        stamp=revision(root)
        require(stamp,"Source scan incomplete")
        report=capture(root,cfg,check,folder/"page.png",expected=check.get("expectedGLB") if models else None)
        current()
        result.update(report)
        require(stamp==revision(root) and all(sha(resolve(root,f["path"]))==f["after"] for f in batch["files"]),
                "Project changed during trial")
        require(report.get("ok") and 200<=report.get("documentStatus",0)<300,"Browser assertions failed")
        if models:
            require(report.get("assetMatched"),"Browser did not load this GLB")
        if check.get("desktopRepeat") is True:
            require(report.get("pixels",{}).get("uniform") is False,"Uniform screenshot")
            second=capture(root,cfg,dict(check,width=1440,height=900),folder/"desktop.png")
            current()
            require(stamp==revision(root) and all(sha(resolve(root,f["path"]))==f["after"] for f in batch["files"]),
                    "Project changed during second check")
            result["issues"]=second.get("issues",[])
            require(second.get("ok") and second.get("documentStatus")==200 and
                    second.get("pixels",{}).get("uniform") is False,"Desktop assertions failed")
            result["desktopVerified"]=True
        return dict(result,source_stamp=stamp,dev_server=bool(cfg.get("url")),verified=True)
    except Exception as exc:
        with LOCK:
            result.update(restore(root,folder))
        return dict(result,ok=False,stale=True,verified=False,
                    error=str(exc)[:220] if isinstance(exc,ValueError) else type(exc).__name__)


def dispatch(path,q):
    workspace=path.parent
    run=q.get("run")
    task=owner(path,run)
    action=q["action"]
    params=q.get("params") or {}
    require(isinstance(params,dict),"Expected JSON object")
    with registry(workspace) as db:
        cfg=config(db,task)
    root=project(cfg["root"],workspace)
    with registry(workspace) as db:
        db.execute("BEGIN IMMEDIATE")
        recover_jobs(db,workspace,root)
    import web_environment as env
    if action=="overview":
        with registry(workspace) as db:
            jobs=[dict(r) for r in db.execute("SELECT id,state,ts FROM webjobs WHERE task=? ORDER BY ts DESC LIMIT 8",(task,))]
            recent=timeline(db,task,32)
        info=inventory(root)
        paths=[f["path"] for f in info["files"]]
        audit=dict(entries=[p for p in paths if p in ("index.html","main.js","model.json","package.json") or p.endswith(("/main.ts","/main.tsx","/page.tsx","/App.tsx","/main.js"))][:16],
                   models=[p for p in paths if p.lower().endswith((".glb",".gltf"))][:24],
                   adapter="studio-scene.mjs" in paths,server="external" if cfg["url"] else "static",
                   last_edit=next((r for r in recent if r["kind"] in ("apply","trial","restore")),None),
                   last_check=next((r for r in recent if r["kind"] in ("check","trial")),None))
        return dict(project=root.name,environment=env.authorized(cfg),commands=env.authorized(cfg) and cfg.get("commands") is True,tooling=env.inspect(root) if env.authorized(cfg) else None,blender=bool(cfg.get('blender')),audit=audit,exports=linked_exports(workspace,task,root),edit=cfg["edit"],input=cfg["input"],build=cfg["build"],jobs=jobs,**info)
    if action=="history":
        with registry(workspace) as db:
            return [dict(id=r["id"],state=r["state"],ts=r["ts"],result=json.loads(r["answer"])) for r in db.execute("SELECT * FROM webjobs WHERE task=? ORDER BY ts DESC LIMIT 8",(task,))]
    if action=="scenario":
        previous=check_folder(workspace,task,identifier(params.get("job")))/"scenario.json"
        require(previous.resolve()==previous and previous.is_file() and plain(previous),"No saved scenario for this job")
        return json.loads(previous.read_text("utf8"))
    if action in ("read","glb","hash"):
        p=resolve(root,params["path"],{"glb"} if action=="glb" else TEXT if action=="read" else SAFE)
        result=dict(path=params["path"],sha256=sha(p))
        if action=="glb":
            result.update(glb(p))
        if action=="read":
            require(p.stat().st_size<=512000,"Use smaller source files")
            result["text"]=p.read_text("utf8")
            require(not re.search(r"(?i)(BEGIN .{0,20}PRIVATE KEY|sk-[a-z0-9_-]{20,}|(?:password|api_key|token)\s*[:=]\s*['\x22][^'\x22]{6,})",result["text"]),"Possible secret in file")
        return result
    jid=identifier(q.get("job"))
    folder=check_folder(workspace,task,jid)
    fingerprint=hashlib.sha256(json.dumps([action,params],sort_keys=True).encode()).hexdigest()
    with registry(workspace) as db:
        db.execute("BEGIN IMMEDIATE")
        job=db.execute("SELECT * FROM webjobs WHERE task=? AND id=?",(task,jid)).fetchone()
        if action=="image":
            require(job and job["state"]=="done","No finished check")
            offset=params.get("offset",0)
            require(type(offset)==int and offset>=0,"Bad offset")
            p=folder/"page.png"
            with p.open("rb") as f:
                f.seek(offset)
                return dict(data=base64.b64encode(f.read(CHUNK*4 if params.get("large") is True else CHUNK)).decode(),bytes=p.stat().st_size)
        if job:
            require(action=="status" or fingerprint==job["hash"],"Job ID already used for different contents")
            state=job["state"]
            if state=="running" and time.time()-job["ts"]>1000:
                state="unknown"
            result=dict(job=jid,state=state,result=json.loads(job["answer"]))
            if state=="done" and (action=="trial" or action=="check" and q.get("wait") is True):
                db.commit()  # Release writer lock before scanning sources.
                saved=result["result"]
                if saved.get("source_stamp") and saved["source_stamp"]!=revision(root):
                    saved.update(ok=False,stale=True,review_hint="Source changed. Use a new job prefix.")
                    saved.setdefault("issues",[]).append(dict(step=0,kind="stale",detail=saved["review_hint"]))
            if state in ("unknown","error") and (folder/"manifest.json").exists():
                result["files"]=[{**m,"current":sha(resolve(root,m["path"]))} for m in json.loads((folder/"manifest.json").read_text())]
            return result
        require(action in ("apply","trial","restore","check","build","link","deps","run","server","exec"),"Unknown job or action")
        require(action=="check" or cfg["edit"],"Read only")
        if action in ("deps","run","server","exec"):
            require(env.authorized(cfg),"Environment access disabled. Select autonomous development in Studio.")
        if action=="exec":
            require(cfg.get("commands") is True,"Project commands disabled. Create a new autonomous task in Studio.")
        if action=="server":
            verb=params.get("action","start")
            require(verb in ("start","restart","stop") and set(params)<={"action"},"Use start, restart or stop")
            db.execute("INSERT INTO server_queue VALUES(?,?,?,?)",(task,jid,run,verb))
        if action=="restore":
            original=db.execute("SELECT kind FROM workers WHERE task=? AND id=?",(task,identifier(params["job"]))).fetchone()
            require(original and original[0] in ("apply","trial"),"Restore applies only to source edits")
        require(action!="link" or cfg.get("blender"),"Not a Blender task")
        require(action!="build" or cfg["build"],"Build disabled")
        require(not db.execute("SELECT 1 FROM webjobs JOIN workers USING(task,id) WHERE state='running' AND root=?",(str(root),)).fetchone(),"Web operation in progress. Check status.")
        db.execute("INSERT INTO workers VALUES(?,?,?,?,?)",(task,jid,str(root),os.getpid(),action))
        db.execute("INSERT INTO webjobs VALUES(?,?,?,'running','null',?)",(task,jid,fingerprint,time.time()))
    if action=="server":return dict(job=jid,state="running")
    def current():
        require(owner(path,run)==task,"Changed owner")
        with registry(workspace) as db:
            require(config(db,task)==cfg,"Revoked")
        project(root,workspace)
    def execute():
        try:
            folder.mkdir(parents=True,exist_ok=False)
            current()
            if action=="deps":
                result=env.dependencies(root,folder,workspace,params,current)
            elif action=="exec":
                result=env.execute_tool(root,folder,params,current)
            elif action=="run":
                result=env.run_script(root,folder,params,current)
            elif action=="trial":
                result=trial(root,folder,params,workspace,current,cfg,task)
            elif action=="link":
                current()
                result=link_export(workspace,task,root,params)
            elif action=="build":
                result=fresh_build(root,folder)
                current()
            elif action=="check":
                before=revision(root)
                links=linked_exports(workspace,task,root)
                if params.get("record") is True:
                    scenario={k:v for k,v in params.items() if k in ("width","height","path","selector","steps")}
                    raw=json.dumps(scenario)
                    require(len(raw)<30000 and not re.search(r"(?i)bearer|password|token|secret|@|mailto|sk-|api.key|[?]|://",raw)
                        and all(s.get("op")!="fill" for s in scenario.get("steps",[])),"Store only non-sensitive checks without field inputs")
                    replace(folder/"scenario.json",raw.encode(),None)
                result=production_capture(root,cfg,params,folder,workspace,task) if params.get("build") else capture(root,cfg,params,folder/"page.png")
                current()
                result["production"]=params.get("build")
                result["dev_server"]=bool(cfg.get("url") and not params.get("dist") and not params.get("build"))
                if any(not item["fresh"] for item in links) or links!=linked_exports(workspace,task,root):
                    result.update(ok=False,review_hint="Linked .blend or GLB has changed. Re-export before review.")
                    result["issues"].append(dict(step=0,kind="stale export",detail="Export does not match source"))
                elif before and before==revision(root):
                    result["exports"]=links
                    result.update(source_stamp=before,review_hint={"web_checks":[jid],"review_stage":"Web"})
                else:
                    result.update(ok=False,review_hint="Source changed during capture or exceeds scan limit. Not reviewable.")
            else:
                with LOCK:
                    current()
                    if action=="apply":
                        result=mutate(root,folder,params,workspace,current)
                    else:
                        result=restore(root,folder.parent/hashlib.sha256(identifier(params["job"]).encode()).hexdigest())
            state="done"
        except Exception as e:
            result={"error":str(e)[:220] if isinstance(e,ValueError) else type(e).__name__}
            state="error"
        if isinstance(result,dict) and (state=="error" or result.get("ok") is False or result.get("restored") is False):
            result["diagnosis"]=diagnosis(action,result)
        with registry(workspace) as db:
            db.execute("UPDATE webjobs SET state=?,answer=? WHERE task=? AND id=?",(state,json.dumps(result),task,jid))
    worker=threading.Thread(target=execute,daemon=True)
    worker.start()
    if action=="check" and q.get("wait") is True:
        # Outside registry transactions. The job survives a disconnected client.
        worker.join(8)
        if not worker.is_alive():
            return dispatch(path,dict(action="status",job=jid,run=run))
    return dict(job=jid,state="running")



# Keep the Tauri pipe responsive while Edge or Git is running.
DESKTOP_JOBS={}
def local(workspace,q):
    if q["op"]=="poll":
        with LOCK:
            key=identifier(q["key"])
            require(key in DESKTOP_JOBS,"Операция недоступна")
            result=DESKTOP_JOBS[key]
            if result is None:return {"pending":True}
            del DESKTOP_JOBS[key]
            if "error" in result:raise ValueError(result["error"])
            return result
    if q["op"] in ("revoke","grants","stop","activity"):
        return desktop(workspace,q)
    key=secrets.token_hex(10)
    with LOCK:
        require(sum(v is None for v in DESKTOP_JOBS.values())<3,"Дождитесь завершения проверки")
        DESKTOP_JOBS[key]=None
    def invoke():
        try:
            result=dict(value=desktop(workspace,q))
        except Exception as exc:
            result=dict(error=str(exc)[:180] if isinstance(exc,ValueError) else type(exc).__name__)
        with LOCK:
            DESKTOP_JOBS[key]=result
    threading.Thread(target=invoke,daemon=True).start()
    return dict(key=key)



def starter(root):
    library=HERE/"node_modules/three"
    for src,dst in [
        ("build/three.module.js","three.module.js"),("build/three.core.js","three.core.js"),
        ("LICENSE","LICENSE.txt"),
        *[("examples/jsm/"+f,"addons/"+f) for f in (
            "loaders/DRACOLoader.js","loaders/KTX2Loader.js","utils/WorkerPool.js","math/ColorSpaces.js","libs/meshopt_decoder.module.js","libs/ktx-parse.module.js","libs/zstddec.module.js","libs/basis/basis_transcoder.js","libs/basis/basis_transcoder.wasm","libs/basis/README.md","libs/draco/gltf/draco_decoder.js","libs/draco/gltf/draco_decoder.wasm","libs/draco/gltf/draco_wasm_wrapper.js","loaders/GLTFLoader.js","utils/BufferGeometryUtils.js","utils/SkeletonUtils.js","controls/OrbitControls.js")]
    ]:
        dest=root/"lib"/dst
        dest.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(library/src,dest)
    for file in ("main.js","index.html"):
        shutil.copyfile(HERE/"three-starter"/file,root/file)
    shutil.copyfile(HERE/"studio-scene.mjs",root/"studio-scene.mjs")
    (root/"model.json").write_text('{"asset":null}',encoding="utf8")
    return dict(root=str(root),**inventory(root))


def revision(root):
    """Detect edits between capture, submission and review. No contents sent to the provider."""
    digest=hashlib.sha256()
    count=0
    for folder,dirs,files in os.walk(root):
        dirs[:]=sorted(d for d in dirs if not d.startswith(".") and not DENY.match(d) and plain(Path(folder)/d))
        for name in sorted(files):
            if name.startswith(".") or name.rsplit(".",1)[-1].lower() not in SAFE:
                continue
            path=Path(folder)/name
            if not plain(path):
                continue
            st=path.stat()
            digest.update(json.dumps([path.relative_to(root).as_posix(),st.st_mtime_ns,st.st_size,st.st_ino]).encode())
            count+=1
            if count>12000:
                return None
    return digest.hexdigest()


def check_folder(workspace,task,jid):
    return workspace/"WebStudio"/hashlib.sha256(task.encode()).hexdigest()/hashlib.sha256(jid.encode()).hexdigest()


def review_scope(workspace,task,ids):
    """Only snapshots selected at an explicit checkpoint leave per-task Web storage."""
    import exchange
    require(isinstance(ids,list) and 1<=len(ids)<=24 and all(identifier(k) for k in ids)
            and len(set(ids))==len(ids),"Expected web_checks with 1–24 distinct check IDs")
    with registry(workspace) as db:
        cfg=config(db,task)
        rows=[db.execute("SELECT state,answer FROM webjobs WHERE task=? AND id=?",(task,k)).fetchone() for k in ids]
    root=project(cfg["root"],workspace)
    current=revision(root)
    require(current,"Too many sources for review. Use a smaller project root.")
    exchange.prepare(workspace/"exchange")
    links=linked_exports(workspace,task,root)
    require(all(x["fresh"] for x in links),"Linked model is outdated")
    copies=[]
    server=None
    frames={}
    for jid,row in zip(ids,rows):
        require(row and row["state"]=="done","Missing or unfinished web check: "+jid)
        result=json.loads(row["answer"])
        require(result.get("exports",[])==links and result.get("sha256") and result.get("source_stamp")==current,"Invalid or stale Web check. Capture again: "+jid)
        if result.get("dev_server"):
            server=cfg.get("server")
            require(cfg.get("server")==server_identity(cfg["url"]),"Server changed")
        require(not result.get("stale") and 200<=result.get("documentStatus",0)<300 and not result["layout"]["hmr"]
                and not any(x["kind"]=="transport" and "ERR_CONNECTION_REFUSED" in x.get("detail","") for x in result["issues"])
                and not any(x["kind"] in ("build","empty canvas","scene","context","decoder") for x in result["issues"]),
                "Page was not ready. Resolve the local failure before paid review: "+jid)
        src=check_folder(workspace,task,jid)/"page.png"
        require(src.resolve()==src and src.is_file() and plain(src) and src.stat().st_nlink==1 and sha(src)==result["sha256"],"Web screenshot changed")
        label=hashlib.sha256((task+"\0"+result["sha256"]).encode()).hexdigest()[:32]
        name="renders/web-"+label+".png"
        dst=exchange.exchange_path(workspace/"exchange",name)
        checks=[dict(job=jid,viewport=result["viewport"],crop=result["cropped"],ok=result["ok"],regions=result.get("regions",[]),
                     steps=[s["op"] for s in result["steps"] if s.get("ok")][:35],
                     failures=[dict(step=i["step"],kind=i["kind"]) for i in result["issues"][:8]])]
        if name in frames:
            frames[name]["checks"].extend(checks)
        else:
            copies.append((src,dst,result["sha256"]))
            frames[name]=dict(sha=result["sha256"],checks=checks)
    for src,dst,digest in copies:
        if not dst.exists():
            payload=src.read_bytes()
            require(hashlib.sha256(payload).hexdigest()==digest,"Web screenshot changed")
            replace(dst,payload,None)
        require(plain(dst) and dst.stat().st_nlink==1 and sha(dst)==digest,"Web review file changed")
    return dict(stamp=current,frames=frames,exports=links,server=server)


def still_current(workspace,task,proof):
    try:
        with registry(workspace) as db:
            cfg=config(db,task)
        return linked_exports(workspace,task,Path(cfg["root"]))==proof.get("exports",[]) and revision(project(cfg["root"],workspace))==proof["stamp"] and (
            not proof.get("server") or proof["server"]==cfg.get("server")==server_identity(cfg["url"]))
    except (OSError,ValueError,sqlite3.Error,KeyError):
        return False


# Each worker belongs to one bridge host. A new process never repeats an old mutation.
def worker_alive(pid):
    if pid==os.getpid():return True
    if os.name!="nt":
        try:os.kill(pid,0);return True
        except ProcessLookupError:return False
    import ctypes
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.OpenProcess.restype=ctypes.c_void_p
    handle=kernel.OpenProcess(0x100000,False,pid)
    if not handle:return ctypes.get_last_error()==5
    try:return kernel.WaitForSingleObject(ctypes.c_void_p(handle),0)==258
    finally:kernel.CloseHandle(ctypes.c_void_p(handle))


def recover_jobs(db,workspace,root):
    rows=db.execute("""SELECT j.task,j.id,w.pid,w.kind FROM webjobs j JOIN workers w USING(task,id)
                       WHERE j.state='running' AND w.root=?""",(str(root),)).fetchall()
    for row in rows:
        if worker_alive(row["pid"]):continue
        folder=check_folder(workspace,row["task"],row["id"])
        state="unknown"
        answer=dict(interrupted=True,error="Worker stopped. Inspect the project before retrying with a new ID.")
        try:
            if row["kind"]=="deps":
                import web_environment as env
                if (folder/"committed").exists():
                    state="done"
                    answer=dict(ok=True,recovered=True,verified=False)
                else:
                    answer.update(env.recover(root,folder))
                    state="error"
            elif row["kind"] in ("apply","trial"):
                manifest=folder/"manifest.json"
                if manifest.is_file():
                    require(folder.resolve()==folder and plain(manifest),"Redirected backup")
                    files=json.loads(manifest.read_text("utf8"))
                    current=[sha(resolve(root,f["path"])) for f in files]
                    if row["kind"]=="apply" and all(val==item["after"] for val,item in zip(current,files)):
                        answer=dict(files=files,verified=False,recovered=True)
                        state="done"
                    else:
                        answer.update(files=files,**restore(root,folder))
                        if answer["restored"]:state="error"
                else:
                    state="error"
                    answer.update(restored=True)
        except (ValueError,KeyError,OSError):
            answer.update(error="Recovery incomplete. Keep the backup. Check locks, conflicts and free space.")
        if state!="done":
            answer["diagnosis"]=diagnosis(row["kind"],answer)
        db.execute("UPDATE webjobs SET state=?,answer=? WHERE task=? AND id=? AND state='running'",
                   (state,json.dumps(answer),row["task"],row["id"]))


def fresh_build(root,folder):
    import web_runtime as runtime
    kind,args=runtime.command(root)
    stamp=revision(root)
    require(stamp,"Project too large for verification")
    # Only the exact standard Vite command may run via npm. Keep custom scripts
    # and lifecycle hooks out of the agent's build permission.
    if kind=="vite" and runtime.standard_build(root):
        args=[runtime.node(),str(runtime.npm_cli()),"--ignore-scripts","run","build","--"]
    else:
        args.append("build")
    if kind=="vite":
        args.extend(["--outDir",str(folder/"dist")])
    else:
        require(not (root/".next").exists() or plain(root/".next"),"Linked .next")
        args+=["--webpack"]
    r=runtime.once(args,root,folder)
    if r["ok"]:
        artifact=folder/"dist"/"index.html" if kind=="vite" else root/".next"/"BUILD_ID"
        require(artifact.is_file() and artifact.resolve()==artifact,"Missing production entry")
        require(stamp==revision(root),"Sources changed during build")
        r.update(entry=sha(artifact),kind=kind,source_stamp=stamp)
    return r


def production_capture(root,cfg,params,folder,workspace,task):
    import web_runtime as runtime
    key=identifier(params["build"])
    with registry(workspace) as db:
        job=db.execute("SELECT state,answer FROM webjobs WHERE task=? AND id=?",(task,key)).fetchone()
    require(cfg["build"] and job and job["state"]=="done","No approved build")
    proof=json.loads(job["answer"])
    require(proof.get("ok") and proof.get("entry") and proof.get("source_stamp")==revision(root),"Refresh build first")
    check={**params,"dist":False}
    if proof.get("kind")=="vite":
        base=check_folder(workspace,task,key)/"dist"
        require(base.resolve()==base and sha(resolve(base,"index.html"))==proof["entry"],"Changed dist")
        return capture(base,dict(input=cfg["input"],spa=True),check,folder/"page.png")
    require(proof.get("kind")=="next" and sha(root/".next"/"BUILD_ID")==proof["entry"],"Rebuild Next.js")
    try:
        info=runtime.launch(root,workspace,True)
        return capture(root,dict(input=cfg["input"],url=info["url"],server=server_identity(info["url"])),check,folder/"page.png")
    finally:runtime.shutdown(root,True)


def linked_exports(workspace,task,root):
    with registry(workspace) as db:
        bindings=[dict(r) for r in db.execute("SELECT path,blend,src,asset FROM model_links WHERE task=? ORDER BY path",(task,))]
    for row in bindings:
        try:
            base=workspace/"Projects"/identifier(task)
            require(base.resolve()==base,"Source folder moved")
            row["fresh"]=sha(resolve(base,row["blend"],{"blend"}))==row["src"] and sha(resolve(root,row["path"],{"glb"}))==row["asset"]
        except (OSError,ValueError):
            row["fresh"]=False
    return bindings

def link_export(workspace,task,root,params):
    base=workspace/"Projects"/identifier(task)
    require(base.resolve()==base,"Source folder moved")
    src=resolve(base,params["blend"],{"blend"})
    out=resolve(root,params["path"],{"glb"})
    require(src.is_file() and out.is_file() and src.stat().st_mtime_ns<=out.stat().st_mtime_ns,"Save .blend first, export again, then deliver")
    source,asset=sha(src),sha(out)
    require(asset==params["asset"] and source==params["src"],"Expected actual SHA-256 for source and GLB")
    require(not glb(out)["validator"]["numErrors"],"Invalid GLB")
    with registry(workspace) as db:
        db.execute("INSERT OR REPLACE INTO model_links VALUES(?,?,?,?,?)",(task,params["path"],params["blend"],source,asset))
    return dict(linked=True,source=source,asset=asset)

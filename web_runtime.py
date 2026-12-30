"""Local project processes with explicit argument vectors. No shell and no ownership of external servers."""
import os, re, ctypes, socket, time, subprocess, tempfile, shutil, threading, json
from pathlib import Path
from web_project import require, plain, inventory, server_identity, registry, revision, resolve, sha

managed={}
guard=threading.RLock()
CREATE=getattr(subprocess,"CREATE_NO_WINDOW",0)

def environment(tmp):
    env={k:v for k,v in os.environ.items() if k.upper() in {"SYSTEMROOT","PATH","PROGRAMFILES","PROGRAMFILES(X86)","LOCALAPPDATA","USERPROFILE","WINDIR","COMSPEC","PATHEXT","SYSTEMDRIVE"}}
    env.update(TEMP=str(tmp),TMP=str(tmp),NEXT_TELEMETRY_DISABLED="1",CI="1",BROWSER="none",NO_COLOR="1",NO_PROXY="localhost,127.0.0.1")
    return env

def node():
    p=shutil.which("node")
    require(p,"Нужен Node.js 22 в PATH")
    return p

def stack(root):
    kinds=inventory(root)["stack"]
    kind=next((k for k in ("next","vite") if k in kinds),None)
    require(kind,"Нужен проект с локальным Next.js или Vite")
    return kind

def command(root):
    kind=stack(root)
    entry=root/"node_modules"/("next/dist/bin/next" if kind=="next" else "vite/bin/vite.js")
    require(entry.is_file() and entry.resolve().is_relative_to(root),"Установите зависимости проекта из lock-файла")
    return kind,[node(),str(entry)]

def error_tail(raw,limit=900):
    msg=re.sub(r"\x1b\[[0-9;]*m","",raw.decode("utf8","replace"))
    return re.sub(r"(?i)(?:https?://|bearer\s+|sk-|(?:password|token|key|secret)\s*[:=]\s*)\S+","[hidden]",msg)[-limit:]

class Tree:
    def __init__(self,args,root,tmp):
        self.handle=None
        self.output=tempfile.TemporaryFile(dir=tmp)
        try:
            self.p=subprocess.Popen(args,cwd=root,env=environment(tmp),stdin=subprocess.DEVNULL,stdout=self.output,stderr=subprocess.STDOUT,creationflags=CREATE)
        except Exception:
            self.output.close()
            raise
        if os.name=="nt":
            kernel=ctypes.WinDLL("kernel32",use_last_error=True)
            ptr=ctypes.c_void_p
            kernel.CreateJobObjectW.restype=ptr
            kernel.SetInformationJobObject.argtypes=[ptr,ctypes.c_int,ptr,ctypes.c_ulong]
            kernel.AssignProcessToJobObject.argtypes=[ptr,ptr]
            kernel.CloseHandle.argtypes=[ptr]
            self.kernel=kernel
            self.handle=kernel.CreateJobObjectW(None,None)
            info=ctypes.create_string_buffer(144)
            ctypes.c_uint32.from_buffer(info,16).value=0x2000
            if not self.handle or not kernel.SetInformationJobObject(self.handle,9,info,144) or not kernel.AssignProcessToJobObject(self.handle,int(self.p._handle)):
                self.close()
                raise ValueError("Не удалось изолировать процесс сервера")
    def owns(self,pid):
        if self.p.poll() is not None:return False
        if self.p.pid==pid:return True
        if not self.handle:return False
        buf=ctypes.create_string_buffer(8192)
        ok=self.kernel.QueryInformationJobObject(ctypes.c_void_p(self.handle),3,buf,len(buf),None)
        return bool(ok and any(ctypes.c_size_t.from_buffer(buf,8+8*i).value==pid for i in range(ctypes.c_uint32.from_buffer(buf,4).value)))
    def tail(self,limit=900):
        size=max(3500,limit*4)
        self.output.seek(max(0,os.fstat(self.output.fileno()).st_size-size))
        return error_tail(self.output.read(size),limit)
    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle=None
        if self.p.poll() is None:
            try:self.p.terminate()
            except OSError:pass
        self.p.wait(timeout=10)
        self.output.close()

def once(args,root,tmp,timeout=180):
    proc=Tree(args,root,tmp)
    try:
        code=proc.p.wait(timeout=timeout)
        return dict(ok=code==0,code=code,diagnosis=proc.tail() if code else "")
    except subprocess.TimeoutExpired:
        raise ValueError("Превышено время операции. Процесс остановлен.")
    finally:proc.close()

def npm_cli():
    npm=Path(node()).parent/"node_modules/npm/bin/npm-cli.js"
    require(npm.is_file(),"Не найден npm из установки Node.js")
    return npm

def standard_build(root):
    pkg=json.loads(resolve(root,"package.json").read_text("utf-8-sig"))
    return (pkg.get("scripts") or {}).get("build")=="vite build"

def install(root,ws):
    stack(root)
    require(not (root/"node_modules").exists(),"Зависимости уже существуют. Автозамена отключена.")
    require(resolve(root,"package-lock.json").is_file(),"Для npm ci нужен package-lock.json")
    npm=npm_cli()
    tmp=ws/"WebStudio"
    tmp.mkdir(exist_ok=True)
    require(plain(tmp),"Недоступна рабочая папка")
    args=[node(),str(npm),"ci","--ignore-scripts","--no-audit","--no-fund","--cache",str(tmp/"npm-cache")]
    # The bundled template is self-contained. Stage its install so an interrupted
    # download cannot strand a partial node_modules or overwrite an existing one.
    from web_project import HERE
    manifests=("package.json","package-lock.json")
    def template():
        return (HERE/"vite-starter").is_dir() and all(sha(resolve(root,name))==sha(HERE/"vite-starter"/name) for name in manifests)
    if not template():
        return once(args,root,tmp,300)
    with tempfile.TemporaryDirectory(dir=root.parent,prefix=".studio-npm-") as staging:
        stage=Path(staging)
        for name in manifests:
            shutil.copyfile(root/name,stage/name)
        result=once(args,stage,tmp,300)
        if result["ok"]:
            require(template() and not (root/"node_modules").exists(),"Проект изменился во время установки")
            (stage/"node_modules").rename(root/"node_modules")
        return result

def shutdown(root=None,production=False):
    with guard:
        for key in list(managed):
            if root is None or key==(root,production):
                managed.pop(key)[0].close()

def launch(root,ws,production=False):
    kind,args=command(root)
    tmp=ws/"WebStudio"
    tmp.mkdir(exist_ok=True)
    require(plain(tmp),"Недоступна рабочая папка")
    key=(root,production)
    with guard:
        if key in managed:
            proc,info=managed[key]
            if proc.p.poll() is None:
                require(info["production"]==production,"Остановите текущий сервер перед сменой режима")
                require(proc.owns(server_identity(info["url"])),"Сменился владелец порта")
                return info
            shutdown(root,production)
        with socket.socket() as s:
            s.bind(("127.0.0.1",0))
            port=str(s.getsockname()[1])
        url="http://127.0.0.1:"+port
        if kind=="next":
            args+=["start" if production else "dev","-H","127.0.0.1","-p",port]
        else:
            if production:args+=["preview"]
            args+=["--host","127.0.0.1","--port",port,"--strictPort"]
        started=time.monotonic()
        proc=Tree(args,root,tmp)
        try:
            while time.monotonic()-started<38 and proc.p.poll() is None:
                try:pid=server_identity(url)
                except ValueError:
                    time.sleep(.18)
                    continue
                require(proc.owns(pid),"Порт занят чужим процессом")
                if kind=="next" and not production:
                    # A bound Next port can precede the creation of generated project files.
                    # Warm up before a capture takes its source fingerprint.
                    import http.client
                    client=http.client.HTTPConnection("127.0.0.1",int(port),timeout=35)
                    try:
                        client.request("HEAD","/")
                        client.getresponse().read()
                    finally:
                        client.close()
                    require(proc.owns(server_identity(url)),"Сервер сменился во время инициализации")
                info=dict(url=url,kind=kind,production=production,ms=int(1000*(time.monotonic()-started)))
                managed[key]=(proc,info)
                return info
            raise ValueError("Сервер не запустился. "+proc.tail()[-120:])
        except Exception:
            proc.close()
            raise

def rebind(ws,root,task,url):
    with guard:
        proc,info=managed[root,False]
        pid=server_identity(url)
        require(info["url"]==url and proc.owns(pid),"Сервер не принадлежит проекту")
        with registry(ws) as db:
            from web_project import config
            cfg=config(db,task)
            require(root==Path(cfg["root"]),"Проект не совпадает")
            cfg.update(url=url,server=pid)
            db.execute("UPDATE grants SET cfg=? WHERE task=?",(json.dumps(cfg),task))
    return True

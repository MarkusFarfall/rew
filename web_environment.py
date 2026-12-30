"""Project-local npm tooling. Only the desktop can issue an environment grant."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import subprocess
import time

import web_project as web
import web_runtime as runtime
from web_project import require, resolve, plain, sha

# Tested together on Node 22.14. New projects only. Retain the versions in existing apps.
VERSIONS={"vite":"8.4.6","@vitejs/plugin-react":"6.4.0","react":"19.3.1","react-dom":"19.3.1",
          "next":"16.5.3","three":"0.188.0","@react-three/fiber":"9.8.2"}
TEMPLATES=("vite","react","three","fiber","next","next-fiber")
MANIFESTS=("package.json","package-lock.json")
PACKAGE=re.compile(r"(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*(?:@[\w~^*.+-]+)?",re.ASCII)

def template(name):
    require(name in TEMPLATES,"Unknown template")
    nextjs=name.startswith("next")
    fiber="fiber" in name
    react=nextjs or name=="react" or fiber
    prod=(["react","react-dom"] if react else [])+(["next"] if nextjs else [])
    if fiber or name=="three":prod+=["three"]
    if fiber:prod+=["@react-three/fiber"]
    dev=[] if nextjs else ["vite"]+(["@vitejs/plugin-react"] if react else [])
    scripts={"dev":"next dev -H 127.0.0.1","build":"next build","start":"next start -H 127.0.0.1"} if nextjs else {
        "dev":"vite --host 127.0.0.1","build":"vite build","preview":"vite preview --host 127.0.0.1"}
    pkg=dict(name="studio-web",private=True,type="module",scripts=scripts,
             dependencies={k:VERSIONS[k] for k in prod},devDependencies={k:VERSIONS[k] for k in dev})
    files={}
    component="""import {useState} from 'react'
export default function App(){
  const [count,set]=useState(0)
  return <main><h1>Studio</h1><button onClick={()=>set(count+1)}>Clicks {count}</button></main>
}
"""
    if fiber:
        component="""import {Canvas} from '@react-three/fiber'
import {useState} from 'react'
export default function App(){
  const [warm,set]=useState(false)
  return <main style={{height:'80vh'}}><button onClick={()=>set(!warm)}>{warm?'Coral':'Mint'}</button>
    <Canvas frameloop="demand" camera={{position:[3,2,4]}}>
      <ambientLight intensity={1.1}/><directionalLight position={[4,6,2]} intensity={2}/>
      <mesh onClick={()=>set(!warm)}><torusKnotGeometry args={[1,.27,128,18]}/>
        <meshStandardMaterial color={warm?'coral':'#31ccb0'}/></mesh>
    </Canvas></main>
}
"""
    if react:
        component=component.replace("<button ","<button id='demo' ")
    if nextjs:
        # Render an inert button until the client has attached handlers.
        component=component.replace("import {useState}", "import {useEffect,useState}").replace(
            "function App(){", "function App(){\n  const [ready,setReady]=useState(false)\n  useEffect(()=>setReady(true),[])").replace(
            "<button id=", "<button disabled={!ready} id=")
        files["app/layout.jsx"]="export default function Layout({children}){return <html lang='ru'><body>{children}</body></html>}\n"
        files["app/page.jsx"]="'use client'\n"+component
    else:
        entry="main.jsx" if react else "main.js"
        files["index.html"]='<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Studio</title></head><body><div id="root"></div><script type="module" src="/'+entry+'"></script></body></html>\n'
        files[entry]="document.querySelector('#root').textContent='Studio'\n"
        if react:
            files["vite.config.js"]="import react from '@vitejs/plugin-react'\nexport default {plugins:[react()]}\n"
            files["App.jsx"]=component
            files[entry]="import {createRoot} from 'react-dom/client'\nimport App from './App.jsx'\ncreateRoot(document.getElementById('root')).render(<App/>)\n"
        elif name=="three":
            files[entry]="""import * as T from 'three'
const scene=new T.Scene(), camera=new T.PerspectiveCamera(45,1,.1,100)
const renderer=new T.WebGLRenderer({antialias:true})
document.body.style.margin='0'
document.querySelector('#root').append(renderer.domElement)
camera.position.z=5
const mesh=new T.Mesh(new T.TorusKnotGeometry(1,.27,128,18),new T.MeshNormalMaterial())
scene.add(mesh)
function draw(){
  camera.aspect=innerWidth/innerHeight
  camera.updateProjectionMatrix()
  renderer.setPixelRatio(Math.min(devicePixelRatio,2))
  renderer.setSize(innerWidth,innerHeight)
  renderer.render(scene,camera)
}
addEventListener('resize',draw)
renderer.domElement.onclick=()=>{mesh.rotation.y+=.4;draw()}
draw()
"""
    return pkg,files

def authorized(cfg):
    return all(cfg.get(k) is True for k in ("edit","build","environment"))

def tool_command(name):
    """Resolve native tools and common Windows JS shims without a command shell."""
    require(isinstance(name,str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,79}",name),"Use a tool name from PATH")
    key=name.lower().removesuffix(".exe")
    require(key not in {"cmd","powershell","pwsh","bash","sh","wsl"},"Pass the project tool and its arguments separately")
    if key in ("npm","npx"):
        cli=runtime.npm_cli().with_name(key+"-cli.js")
        require(cli.is_file(),"Missing npm CLI")
        return [runtime.node(),str(cli)]
    found=shutil.which(name)
    if found and (os.name!="nt" or found.lower().endswith(".exe")):
        return [found]
    if key in ("pnpm","yarn","corepack"):
        candidates=[]
        if found:
            base=Path(found).parent
            candidates.extend([base/(key+".js"),base/"node_modules"/key/"bin"/(key+".cjs")])
        candidates.append(Path(runtime.node()).parent/"node_modules/corepack/dist"/(key+".js"))
        for script in candidates:
            if script.is_file():return [runtime.node(),str(script)]
    raise ValueError("Tool unavailable. Use an installed executable, a local package via npm exec, or a project script.")

def execute_tool(root,folder,params,current):
    require(set(params)<={"argv","cwd","timeout"},"Use argv, cwd and timeout")
    argv=params.get("argv")
    require(isinstance(argv,list) and 0<len(argv)<=256 and all(isinstance(x,str) and "\0" not in x for x in argv)
            and sum(map(len,argv))<=28000,"Use a nonempty list of arguments")
    timeout=params.get("timeout",300)
    require(type(timeout) is int and 1<=timeout<=900,"Timeout must be 1 to 900 seconds")
    cwd=params.get("cwd",".")
    require(isinstance(cwd,str) and 0<len(cwd)<360,"Invalid cwd")
    directory=root
    if cwd!=".":
        for part in cwd.split("/"):
            require(part and part==part.strip(" .") and not re.search(r'[:\\*?"<>|\x00-\x1f]',part),"Invalid cwd")
            directory=directory/part
            require(directory.is_dir() and plain(directory) and directory.resolve()==directory and directory.is_relative_to(root),"Choose a project subfolder")
    args=tool_command(argv[0])+argv[1:]
    current()
    proc=runtime.Tree(args,directory,folder)
    try:
        deadline=time.monotonic()+timeout
        while True:
            remaining=deadline-time.monotonic()
            if remaining<=0:
                return dict(ok=False,tool=argv[0],timedOut=True,error="Command timed out. Inspect partial changes before retrying.")
            try:
                code=proc.p.wait(timeout=min(.5,remaining))
                break
            except subprocess.TimeoutExpired:
                current()
        current()
        output=proc.tail(8192)
        return dict(ok=code==0,tool=argv[0],code=code,output=output,truncated=len(output)>=8192)
    finally:
        proc.close()

def inspect(root):
    pkg=resolve(root,"package.json")
    scripts=[]
    if pkg.exists() and pkg.stat().st_size<1000000:
        try:data=json.loads(pkg.read_text("utf-8-sig"))
        except ValueError:data={}
        scripts=[s for s in (data.get("scripts") or {}) if re.fullmatch(r"[\w][\w:.-]{0,80}",s)][:64]
    tools=[]
    for name in ("node","npm","npx","corepack","pnpm","yarn","bun","deno","python","uv","git","cargo","go","dotnet"):
        try:tool_command(name)
        except (ValueError,OSError):continue
        tools.append(name)
    locks=[name for name in ("package-lock.json","npm-shrinkwrap.json","pnpm-lock.yaml","yarn.lock","bun.lock","bun.lockb") if (root/name).is_file()]
    return dict(tools=tools,lockfiles=locks,templates=TEMPLATES,lock=resolve(root,"package-lock.json").is_file(),
                node=bool(shutil.which("node")),npmScripts=scripts)

def run_script(root,folder,params,current):
    script=params.get("script")
    require(set(params)=={"script"} and script in inspect(root)["npmScripts"],"Choose a named script from web overview")
    current()
    result=runtime.once([runtime.node(),str(runtime.npm_cli()),"--ignore-scripts","run",script],root,folder,180)
    current()
    return dict(result,script=script)

def packages(params,key):
    values=params.get(key,[])
    require(isinstance(values,list) and len(values)<=64 and all(isinstance(v,str) and len(v)<240 and PACKAGE.fullmatch(v) for v in values),
            "Use npm package names, optionally scoped and versioned")
    return values

def identity(p):
    if not p.exists() and not p.is_symlink():return None
    require(plain(p) and p.is_dir(),"Linked or invalid node_modules")
    return str(p.stat().st_ino)

def recover(root,folder):
    """Only reverse moves of known directories. Never replace a competing edit."""
    journal=folder/"environment.json"
    if not journal.exists():return dict(restored=True)
    info=json.loads(journal.read_text("utf8"))
    name=info["stage"]
    require(re.fullmatch(r"\.studio-deps-[\w-]+",name),"Invalid npm staging path")
    stage=root.parent/name
    require(plain(stage) and stage.resolve()==stage,"Missing npm staging area")
    modules=root/"node_modules"
    previous=stage/"previous"
    if identity(modules)==info["new"]:
        require(not (stage/"node_modules").exists(),"Staging area changed")
        modules.rename(stage/"node_modules")
    if identity(previous) is not None:
        require(identity(previous)==info["old"] and identity(modules) is None,"Module conflict. Keep previous directory.")
        previous.rename(modules)
    require(identity(modules)==info["old"],"Module directory changed")
    if (folder/"manifest.json").exists():return web.restore(root,folder)
    return dict(restored=True)

def dependencies(root,folder,ws,params,current):
    require(set(params)<={"template","add","dev","remove","scripts"},"Unknown npm option")
    add,dev,remove=[packages(params,k) for k in ("add","dev","remove")]
    source={n:sha(resolve(root,n)) for n in MANIFESTS}
    old=identity(root/"node_modules")
    files={}
    if "template" in params:
        require(not any(root.iterdir()),"Template requires an empty project. Preserve existing files and use add/dev instead.")
        pkg,files=template(params["template"])
    else:
        require(source["package.json"],"Create package.json first or use a template in an empty project")
        pkg=json.loads((root/"package.json").read_text("utf-8-sig"))
    require(not pkg.get("workspaces") and not any((root/n).exists() for n in ("pnpm-lock.yaml","yarn.lock","bun.lock","bun.lockb","npm-shrinkwrap.json")),
            "This operation requires a single npm project. Preserve the project's package manager.")
    scripts=params.get("scripts",False)
    require(type(scripts) is bool,"scripts must be boolean")
    tmp=ws/"WebStudio"
    stage=Path(tempfile.mkdtemp(prefix=".studio-deps-",dir=root.parent))
    keep=False
    try:
        if source["package.json"]:
            shutil.copyfile(root/"package.json",stage/"package.json")
        else:
            (stage/"package.json").write_text(json.dumps(pkg,indent=2)+"\n","utf8")
        if source["package-lock.json"]:shutil.copyfile(root/"package-lock.json",stage/"package-lock.json")
        commands=[]
        if remove:commands.append(["uninstall",*remove])
        if add:commands.append(["install","--save-exact",*add])
        if dev:commands.append(["install","--save-dev","--save-exact",*dev])
        if not commands:commands=[["ci" if source["package-lock.json"] else "install"]]
        for command in commands:
            current()
            args=[runtime.node(),str(runtime.npm_cli()),*command,"--no-audit","--no-fund","--cache",str(tmp/"npm-cache")]
            if not scripts:args.append("--ignore-scripts")
            result=runtime.once(args,stage,tmp,300)
            if not result["ok"]:return result
        current()
        require(identity(root/"node_modules")==old,"node_modules changed during npm install")
        (stage/"node_modules").mkdir(exist_ok=True)
        new=identity(stage/"node_modules")
        for name in MANIFESTS:
            require(sha(resolve(root,name))==source[name],"Manifest changed during npm install")
            dest=resolve(stage,name)
            if sha(dest)!=source[name]:files[name]=dest.read_text("utf-8-sig")
        changes=[dict(path=k,before=source.get(k),text=v) for k,v in files.items()]
        metadata=dict(stage=stage.name,old=old,new=new)
        web.replace(folder/"environment.json",json.dumps(metadata).encode(),None)
        keep=True
        try:
            changed=web.mutate(root,folder,dict(files=changes),ws,current) if changes else {"files":[]}
            current()
            if old is not None:(root/"node_modules").rename(stage/"previous")
            current()
            (stage/"node_modules").rename(root/"node_modules")
            current()
            web.replace(folder/"committed",b"ready",None)
        except Exception:
            recover(root,folder)
            raise
        keep=old is not None
        return dict(ok=True,files=changed["files"],stack=web.inventory(root)["stack"],previous=stage.name+"/previous" if keep else None,
                    next="Start or restart via web server. Check the route and build.")
    finally:
        if not keep:shutil.rmtree(stage,ignore_errors=True)

# Server ownership stays with the desktop even when the agent runs in --host.
def serve_pending(path):
    ws=path.parent
    with web.registry(ws) as db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("""SELECT q.*,j.ts,w.root,w.pid FROM server_queue q
            JOIN webjobs j USING(task,id) JOIN workers w USING(task,id)
            WHERE j.state='running' AND w.kind='server' ORDER BY j.ts LIMIT 1""").fetchone()
        if not row:return
        task,jid=row["task"],row["id"]
        db.execute("DELETE FROM server_queue WHERE task=? AND id=?",(task,jid))
        db.execute("UPDATE workers SET pid=? WHERE task=? AND id=?",(os.getpid(),task,jid))
    def valid(db):
        cfg=web.config(db,task)
        require(authorized(cfg) and cfg["root"]==row["root"] and web.owner(path,row["run"])==task,"Grant or task changed")
        return cfg
    started=False
    try:
        require(time.time()-row["ts"]<60 and web.worker_alive(row["pid"]),"Server request expired")
        with web.registry(ws) as db:cfg=valid(db)
        root=web.project(row["root"],ws)
        verb=row["verb"]
        state=web.live_status(ws,root,dict(id=task))
        require(not state["url"] or state["owned"],"External server already attached. Do not stop it.")
        if state["owned"] and verb in ("restart","stop"):
            if state["kind"]=="static":web.close_static(root)
            else:runtime.shutdown(root)
        url=""
        pid=None
        if verb!="stop":
            if not state["owned"] or verb=="restart":
                if any(k in web.inventory(root)["stack"] for k in ("vite","next")):
                    runtime.launch(root,ws)
                else:web.desktop(ws,dict(op="start",root=str(root)))
                started=True
            state=web.live_status(ws,root,{})
            require(state["owned"] and state["url"],"Server failed to start")
            if state["kind"]!="static":url,pid=state["url"],state["server"]
        with web.registry(ws) as db:
            db.execute("BEGIN IMMEDIATE")
            require(valid(db)==cfg,"Binding changed")
            cfg.update(url=url,server=pid)
            db.execute("UPDATE grants SET cfg=? WHERE task=?",(json.dumps(cfg),task))
            answer=dict(ok=True,kind=state["kind"],running=verb!="stop",bound=bool(url))
            db.execute("UPDATE webjobs SET state='done',answer=? WHERE task=? AND id=?",(json.dumps(answer),task,jid))
    except Exception as exc:
        if started:
            runtime.shutdown(root)
            web.close_static(root)
        error=str(exc)[:240] if isinstance(exc,ValueError) else type(exc).__name__
        with web.registry(ws) as db:
            db.execute("UPDATE webjobs SET state='error',answer=? WHERE task=? AND id=?",(json.dumps(dict(error=error)),task,jid))

def monitor(path):
    ws=path.parent
    while True:
        time.sleep(.75)
        if not (ws/"WebStudio"/"registry.db").is_file():continue
        try:serve_pending(path)
        except (OSError,web.sqlite3.Error):time.sleep(1)

"""Live tests use only synthetic projects. Explicit opt-in, v2 only, no automatic retries."""
import sys, time, os, json, subprocess, tempfile, hashlib, io, contextlib, secrets
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import api_routes, companion, critic, sessions, work, web_project, web_cli, exchange
TASKS=dict(
    ui=dict(task="Исправь страницу магазина на телефоне и на ПК. Название, цена, кнопка заказа и описание должны быть видны полностью и не перекрывать друг друга. Проверь, что выбранный размер сохраняется после перезагрузки.",stack=["HTML"],blender=False),
    model=dict(task="Сделай в Blender модель настольной лампы с подставкой, стойкой и оранжевым плафоном. Покажи её на сайте Three.js целиком вместе с карточкой товара. Фон тёмный. На телефоне и ПК ничего не перекрывает модель. Проверь поворот и сброс вида.",stack=["three"],blender=True),
    game=dict(task="Исправь веб-игру с двумя комнатами на Three.js. Не давай взять ключ из другой комнаты, исключи дублирование, проверь возврат, счётчик, сброс и прохождение после перезапуска.",stack=["three"],blender=False),
)

def log(*args):
    print(*args,flush=True)

def account(secret,root):
    def vault(q):
        if q.get("slot")!="v2":return "empty" if q["action"]=="nyx_status" else ""
        return "session" if q["action"]=="nyx_status" else secret
    def send(key,body):
        start=time.monotonic()
        payload=companion.request(key,body)
        u=payload.get("usage") or {}
        log("API",body["model"],body["max_tokens"],"t",round(time.monotonic()-start,1),"in/out",u.get("input_tokens"),u.get("output_tokens"),"microUSD",companion.usage_cost(u))
        return payload
    return api_routes.Routes(root/"test-config",vault,send=send)

def plan(routes,key,root):
    proc=subprocess.Popen(["node","desktop/web_plan_probe.cjs"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,encoding="utf8")
    try:
        def step(value):
            proc.stdin.write(json.dumps(value)+"\n")
            proc.stdin.flush()
            return json.loads(proc.stdout.readline())
        data=step(TASKS[key])
        for i in range(2):
            if "body" not in data:break
            data=step(routes.plan(data["body"]))
        if "error" in data:raise ValueError(data["error"])
        proc.stdin.close()
        if proc.wait(6)!=0:raise ValueError("Planner failed")
        spec=data["spec"]
        h=spec["hints"]
        text=h.get("production",{}).get("text","")
        log("PLAN",key,h.get("editor"),h.get("mode"),h.get("skills"),len(text),data["notes"])
        (root/(key+".json")).write_text(json.dumps(spec,ensure_ascii=False,indent=2),encoding="utf8")
        return spec
    finally:
        if proc.poll() is None:proc.kill()
        proc.wait()

def html(broken=False):
    return """<!doctype html><html lang=ru><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1">
<style>
*{box-sizing:border-box}body{margin:0;font:18px Arial;background:#ecefea;color:#163a32}
main{width:min(92%,930px);margin:4vh auto;background:white;padding:24px;border-radius:20px;display:grid;grid-template-columns: 45% 1fr;gap:25px}
article{min-width:0}h1{margin:10px 0;font-size:30px}button{min-height:44px;border:1px solid #4d7564;padding:0 18px;background:white;border-radius:9px}
button[aria-pressed=true]{background:#c6eadb}
#order{display:block;width:100%;color:white;background:#175845;font-size:20px;margin-top:20px}
b{display:block;font-size:28px}aside{border-radius:15px;min-height:170px;background:#e5e0d8;display:grid;place-items:center}
@media(max-width:680px){main{grid-template-columns:1fr;padding:15px;gap:15px}h1{font-size:26px}svg{height:170px}}
""" + ("""@media(max-width:680px){h1{width:180px;white-space:nowrap;overflow:hidden}#order{position:relative;top:-82px;width:585px;height:85px}b{position:relative;top:90px;z-index:2;color:#c40b3c;font-size:45px}}""" if broken else "")+"""
</style><title>Витрина</title>
<main><aside><svg viewBox="0 0 240 260" width="220" height="260"><path d="M92 20 Q120 50 148 20 L195 42 225 108 189 124 171 95 171 231 69 231 69 95 51 124 15 108 45 42Z" fill="#406c5e"/><path d="M92 20 Q120 65 148 20" stroke="#c3decd" stroke-width="6" fill="none"/></svg></aside>
<article><small>КОЛЛЕКЦИЯ / 01</small><h1>Футболка из органического хлопка</h1>
<p>Свободный крой. Глубокий зелёный цвет.</p><b>2 490 ₽</b>
<p>Выберите размер</p>
<button id=s>S</button> <button id=m>M</button> <button id=l>L</button>
<button id=order>Оформить заказ</button></article></main>
<script>const pick=id=>{for(const el of document.querySelectorAll('button:not(#order)')) el.setAttribute('aria-pressed',String(el.id===id));document.body.dataset.size=id}
pick(localStorage.size||'s');m.onclick=()=>{pick('m');""" + ("" if broken else "localStorage.size='m'") + """};</script></html>"""

def make(root,key,number=0):
    ws=root/(key+"-"+secrets.token_hex(4))
    ws.mkdir()
    exchange.prepare(ws/"exchange")
    db=work.Journal(ws/"projects.sqlite3")
    specfile=root/(key+".json")
    spec=json.loads(specfile.read_text("utf8")) if specfile.exists() else dict(task=TASKS[key]["task"],mode="edit",save=True,history=True,webProject=TASKS[key])
    assert spec["history"] and spec["save"]
    db.dispatch(dict(op="prepare",id="demo",spec=spec))
    assert critic.initialize_task(db.path,"demo",dict(model=companion.HAIKU,budget=250000,enabled=True,mode="auto",cadence="balanced"),{companion.HAIKU:True})
    project=Path(web_project.desktop(ws,dict(op="three" if key in ("model","game") else "new"))["root"])
    web_project.grant(ws,"demo",dict(root=str(project),edit=True,input=True),spec)
    owner=secrets.token_hex(16)
    sessions.STUDIO_APPROVAL=True
    begin=db.dispatch(dict(id="demo",op="begin",run=owner,spec=spec))
    return ws,db,project,owner,begin["rev"]

def web(db,owner,*args):
    output=io.StringIO()
    try:
        with contextlib.redirect_stdout(output):
            web_cli.cli(list(args),owner,lambda q:web_project.dispatch(db.path,q),json.loads)
    except SystemExit:
        if args[0]!="check":raise
    r=json.loads(output.getvalue())
    assert r.get("state","done")=="done",r.get("result",{}).get("error","no result")
    return r.get("result",r)

def capture(ws,db,owner,key,broken=False,phase="before",widths=(1100,390)):
    def call(*args):return web(db,owner,*args)
    changes=[]
    def put(path,text):
        changes.append(dict(path=path,before=call("hash",path)["sha256"],text=text))
    steps=[]
    if key=="ui":
        put("index.html",html(broken))
        steps=[dict(op="click",selector="#m"),dict(op="state",selector="body",attr="data-size",value="m"),dict(op="reload"),dict(op="state",selector="body",attr="data-size",value="m")]
    if key=="game":
        code="""import * as THREE from 'three'
import {observeScene} from './studio-scene.mjs'
const canvas=document.querySelector('#viewer')
const gl=new THREE.WebGLRenderer({canvas,antialias:true}),scene=new THREE.Scene()
gl.setSize(innerWidth,innerHeight,false)
const k=innerWidth/innerHeight
const camera=new THREE.OrthographicCamera(-7*k,7*k,7,-7,.1,50)
camera.position.set(0,6,11);camera.lookAt(0,0,0)
scene.background=new THREE.Color(0x101820)
scene.add(new THREE.HemisphereLight(0xffffff,0x849ada,2))
observeScene(gl,scene)
function make(name,color,x,y,w,h,d){
 const o=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),new THREE.MeshStandardMaterial({color}))
 o.position.set(x,y,0);o.name=name;scene.add(o);return o
}
make('start',0x215366,-1.5,0,2.85,.2,4);make('room',0x394866,1.5,0,2.85,.2,4)
const player=make('player',0x51d5ac,0,.7,.72,1.2,.72)
const key=make('key',0xffb02d,2.3,.5,.46,.8,.26)
const title=document.querySelector('#title')
document.querySelector('small').textContent='ДВЕ КОМНАТЫ'
document.querySelector('#status').textContent='← → ход · E взять ключ · R заново'
let room=0,count=0
function draw(){
 player.position.x=room?1.15:-1.5
 key.visible=!count;canvas.dataset.state=room+'-'+count
 title.textContent='Комната '+(room+1)+' · Ключи '+count+'/1'
 gl.render(scene,camera)
}
function reset(){room=count=0;draw()}
document.querySelector('#reset').textContent='Сброс'
document.querySelector('#reset').onclick=reset
addEventListener('keydown',e=>{
 if(e.key==='ArrowRight')room=1
 if(e.key==='ArrowLeft')room=0
 if(e.key==='e'&&room===1)count=1
 if(e.key==='r')reset()
 draw()
})
draw();canvas.dataset.ready='true'
"""
        put("main.js",code.replace("&&room===1)count=1",")count++") if broken else code)
        def state(v):return dict(op="state",selector="#viewer",attr="data-state",value=v)
        def stroke(k):return dict(op="key",value=k)
        read=dict(op="scene",selector="#viewer")
        steps=[state("0-0"),read,stroke("e"),state("0-0"),stroke("ArrowRight"),stroke("e"),stroke("e"),state("1-1"),read,
               stroke("ArrowLeft"),state("0-1"),stroke("r"),state("0-0"),read,dict(op="reload"),state("0-0"),stroke("ArrowRight"),stroke("e"),state("1-1"),read]
    if key=="model":
        import shutil
        src=ws/"exchange/lamp.glb"
        shutil.copyfile(ws.parent/"lamp.glb",src)
        if phase=="before":
            changes.append(dict(path="lamp.glb",before=None,asset=src.name,sha256=web_project.sha(src)))
            put("model.json",'{"asset":"lamp.glb"}')
        code=(web_project.HERE/"three-starter/main.js").read_text("utf8")
        code=code.replace("Просмотр модели","Лампа · 01").replace("Потяните, чтобы повернуть модель","Поворот мышью")
        if broken:code=code.replace("radius*4.6","radius*1.85").replace("scene.add(object)",'object.getObjectByName("Shade").material.color.set(0x0578ff);scene.add(object)')
        if not broken:
            code=code.replace("radius*4.6","radius*5.1")
            page=(web_project.HERE/"three-starter/index.html").read_text("utf8")
            page=page.replace("STUDIO / THREE.JS","СВЕТ   /   НАСТОЛЬНАЯ ЛАМПА").replace("</header>",'<div style="font:16px system-ui;margin-top:6px">Апельсин · металл · 4 900 ₽</div></header>').replace("header{top:6%","header{top:3%;width:fit-content;max-width:90%;border:1px solid #426065;background:#1d303e;border-radius:15px;padding:16px")
            put("index.html",page)
        put("main.js",code)
        steps=[dict(op="state",selector="#viewer",attr="data-ready",value="true"),dict(op="scene",selector="canvas"),
               dict(op="drag",selector="#viewer",dx=115,dy=10),dict(op="scene",selector="canvas",after=1,changedCamera=1),
               dict(op="click",selector="#reset"),dict(op="scene",selector="canvas",after=3,sameCamera=1),dict(op="inspect",selector="header"),dict(op="fits",selector="#reset")]
    call("apply","write-"+phase,json.dumps(dict(files=changes)))
    ids=[]
    for width in widths:
        jid=phase+"-"+str(width)
        r=call("check",jid,json.dumps(dict(width=width,height=790,steps=steps)),str(ws/(jid+".png")))
        log("BROWSER",key,jid,r["ok"],[x["kind"] for x in r["issues"]],r["layout"]["overflow"])
        if key=="game" and not broken:
            assert r["ok"] and len(r["steps"])==20
            assert [next(o["matrix"][12] for o in x["scene"]["objects"] if o["name"]=="player") for x in r["steps"] if "scene" in x]==[-1.5,1.15,-1.5,1.15]
        ids.append(jid)
    return ids

def inspect_review(routes,db,rev):
    critic.review(db.path,db.path.parent,routes)
    with companion.connection(db.path) as conn:
        answer=critic.result(conn,"demo",rev)
        row=conn.execute("SELECT state,note,cost,summary FROM critiques ORDER BY id DESC LIMIT 1").fetchone()
        log("CRITIC",dict(row) if row else None)
        if row:
            issues=[dict(r) for r in conn.execute("SELECT id,state,text FROM critic_remarks ORDER BY id")]
            log("REMARKS",issues)
        return answer

def baseline(routes,root,key):
    ws,db,project,owner,rev=make(root,key)
    log("PROJECT",ws.name)
    ids=capture(ws,db,owner,key,True)
    data=dict(verified="Проверить страницу",next="Исправить замечания",review_stage="Сайт")
    q=dict(id="demo",op="mark",run=owner,rev=rev,data=data,update=secrets.token_hex(12))
    r=db.dispatch(q)
    log("DEFAULT CHECK",r.get("critic",{}).get("state"))
    import shutil
    data["review_frames"]=[]
    for jid in ids:
        target="renders/"+jid+".png"
        shutil.copyfile(ws/(jid+".png"),ws/"exchange"/target)
        data["review_frames"].append(target)
    r=db.dispatch(dict(q,rev=r["rev"],update=secrets.token_hex(12)))
    log("MANUAL CHECK",r.get("critic",{}).get("state"))
    inspect_review(routes,db,r["rev"])


def cycle(routes,root,key):
    ws,db,project,owner,rev=make(root,key)
    log("PROJECT",ws.name)
    for phase in ["before","after"]:
        ids=capture(ws,db,owner,key,phase=="before",phase)
        data=dict(verified="Два снимка страницы",next="Сверить замечания",review_stage="Web",web_checks=ids)
        if phase=="after":
            with companion.connection(db.path) as conn:
                opened=conn.execute("SELECT id,frame FROM critic_remarks WHERE task='demo' AND state='open' AND delivered IS NOT NULL").fetchall()
            data["critic_progress"]=[dict(id=item["id"],state="corrected",web_check=ids[1] if previous.get(item["frame"])==390 else ids[0]) for item in opened]
        q=dict(id="demo",op="mark",run=owner,rev=rev,data=data,update=secrets.token_hex(12))
        r=db.dispatch(q)
        rev=r["rev"]
        previous={k:v["checks"][0]["viewport"][0] for k,v in r["data"]["web_evidence"]["frames"].items()}
        log("MARK",phase,r.get("critic",{}).get("state"),r.get("coverage"))
        assert r.get("critic",{}).get("state")=="pending"
        answer=inspect_review(routes,db,rev)
        log("RETURN",answer["state"],len(answer.get("remarks",[])))
        assert db.dispatch(q)["rev"]==rev
        with companion.connection(db.path) as conn:
            log("COVERAGE",critic.coverage(conn,"demo",r["data"]))
            assert not conn.execute("SELECT count(*) FROM critiques WHERE state='pending'").fetchone()[0]
    return ws


def batch(routes,root):
    """Twenty actual responsive breakpoints, one intentionally broken variant."""
    ws,db,_,owner,rev=make(root,"ui")
    log("PROJECT",ws.name)
    def call(*args):return web(db,owner,*args)
    bad="@media(min-width:411px) and (max-width:429px){#order{width:560px;position:relative;top:-118px;height:132px}b{visibility:hidden}}"
    code=html().replace("</style>",bad+"</style>")
    change=dict(path="index.html",before=call("hash","index.html")["sha256"],text=code)
    call("apply","responsive",json.dumps(dict(files=[change])))
    ids=[]
    for width in [320,345,370,390,405,420,440,460,495,560,645,680,720,768,830,900,1000,1100,1280,1440]:
        jid="w"+str(width)
        steps=[dict(op="inspect",selector="b"),dict(op="fits",selector="#order")]
        report=call("check",jid,json.dumps(dict(width=width,height=800,steps=steps)))
        log("WIDTH",width,report["ok"],[x["kind"] for x in report["issues"]])
        ids.append(jid)
    data=dict(verified="Сверка адаптивной карточки по ширинам",next="Исправить подтверждённые проблемы",review_stage="Web",web_checks=ids)
    mark=db.dispatch(dict(id="demo",op="mark",run=owner,rev=rev,data=data,update=secrets.token_hex(12)))
    assert mark["critic"]["state"]=="pending"
    log("BATCH",mark["coverage"])
    r=inspect_review(routes,db,mark["rev"])
    with companion.connection(db.path) as conn:
        coverage=critic.coverage(conn,"demo",mark["data"])
        log("BATCH VERDICT",r["state"],coverage)
        assert coverage["described"]==20


def game_sequence(routes,root):
    ws,db,_,owner,rev=make(root,"game")
    log("PROJECT",ws.name)
    full=capture(ws,db,owner,"game",False,"verified",widths=(1100,))
    ids=[]
    def state(v):return dict(op="state",selector="#viewer",attr="data-state",value=v)
    def key(k):return dict(op="key",value=k)
    for job,actions,expected in [
        ("start",[],"0-0"),("reach",[key("ArrowRight")],"1-0"),
        ("taken",[key("ArrowRight"),key("e")],"1-1"),
        ("return",[key("ArrowRight"),key("e"),key("ArrowLeft")],"0-1")]:
        steps=[state("0-0"),*actions,state(expected),dict(op="scene",selector="#viewer")]
        r=web(db,owner,"check",job,json.dumps(dict(width=390,height=790,steps=steps)),str(ws/(job+".png")))
        visible={o["name"] for o in r["steps"][-1]["scene"]["objects"]}
        assert r["ok"] and "player" in visible and ("key" in visible)==expected.endswith("0")
        ids.append(job)
    tests=["Порядок экранов телефона — старт, вход во вторую комнату, подбор, возвращение. Отдельный широкий вид после повторного прохождения.",
           "В Edge проверены счётчик до и после каждого действия, возврат, повторный ввод, сброс и повторное прохождение после перезагрузки. Игрок виден во всех состояниях. Объект ключа есть в видимом графе сцены только до получения."]
    data=dict(verified="Игровые состояния подтверждены в Edge",next="Сверить видимый результат",review_stage="Web · переходы",web_checks=ids+full,
        checkpoints=dict(review=dict(features=["Зелёный прямоугольник — игрок. Небольшой жёлтый предмет во второй комнате — ключ. Счётчик показывает количество взятых ключей из общего числа."],tests=tests)))
    out=db.dispatch(dict(id="demo",op="mark",run=owner,rev=rev,data=data,update=secrets.token_hex(12)))
    log("SEQUENCE",out["coverage"])
    return inspect_review(routes,db,out["rev"])

"""Private Studio critic. Agent can only propose checkpoints and read its own verdicts."""
import json,threading,time
from companion import connection,context,redact,request,SYSTEM

DEFAULT=dict(mode="off",level="Обычный",role="Авто",rounds=2,wait=20,budget=50000,images=False,requirements=True,technical=True)
ROLES=("Авто","Арт-директор","Реализм","Анимация","Техническая проверка","Геймдизайн","Приёмка")
SCHEMA="""
CREATE TABLE IF NOT EXISTS critic_settings(task TEXT PRIMARY KEY,prefs TEXT,spent INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS critiques(task TEXT,rev INTEGER,stage TEXT,round INTEGER,state TEXT,answer TEXT,cost INTEGER,created REAL,PRIMARY KEY(task,rev));
"""
def setup(path):
    with connection(path) as db:
        db.executescript(SCHEMA)

def config(db,name):
    r=db.execute("SELECT * FROM critic_settings WHERE task=?",(name,)).fetchone()
    return (json.loads(r["prefs"]),r["spent"]) if r else (DEFAULT.copy(),0)

def queue(db,name,rev,data,trigger,stage):
    prefs,spent=config(db,name)
    mode=prefs["mode"]
    if trigger!="manual" and (mode in ("off","manual") or (mode=="final" and trigger!="finish") or
        (mode=="major" and trigger!="finish" and not stage)):return
    plan=data.get("plan")
    done=sum(isinstance(x,dict) and x.get("state")=="done" for x in plan) if isinstance(plan,list) else 0
    stage=str(stage or ("Финал" if trigger=="finish" else "Этап "+str(done)))[:90]
    count=db.execute("SELECT count(*) FROM critiques WHERE task=? AND stage=? AND state NOT IN ('error','skip')",(name,stage)).fetchone()[0]
    if count>=prefs["rounds"]:return dict(state="limit",answer="Round limit. Verify independently and continue.")
    if spent>=prefs["budget"]:return dict(state="skip",answer="Critic budget exhausted. Continue.")
    db.execute("INSERT OR IGNORE INTO critiques VALUES(?,?,?,?,?,?,?,?)",(name,rev,stage,count+1,"pending","",0,time.time()))
    return dict(state="pending",wait=prefs["wait"],stage=stage,round=count+1)

def panel(path,q):
    name=q["id"]
    setup(path)
    with connection(path) as db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT rev,body FROM revisions WHERE project=? ORDER BY rev DESC LIMIT 1",(name,)).fetchone()
        if not row:raise ValueError("Нет задачи")
        if "prefs" in q:
            p={k:q["prefs"][k] for k in DEFAULT}
            if (p["mode"] not in ("off","manual","major","all","final") or p["role"] not in ROLES or p["level"] not in ("Мягкий","Обычный","Строгий")
                or p["rounds"] not in range(1,6) or p["wait"] not in (15,20,30,45,60) or not 0<=p["budget"]<=10000000
                or any(type(p[k])!=bool for k in ("technical","images","requirements"))):raise ValueError("Проверьте параметры")
            db.execute("INSERT INTO critic_settings(task,prefs) VALUES(?,?) ON CONFLICT(task) DO UPDATE SET prefs=excluded.prefs",(name,json.dumps(p)))
            if p["mode"]=="off":
                db.execute("UPDATE critiques SET state='skip',answer='Отключено' WHERE task=? AND state='pending'",(name,))
        prefs,spent=config(db,name)
        if q.get("manual") and prefs["mode"]!="off":
            res=queue(db,name,row["rev"],json.loads(row["body"]),"manual","По запросу "+str(row["rev"]))
            if res["state"]!="pending":raise ValueError("Лимит проверок или бюджета")
        return dict(prefs=prefs,spent=spent,items=[dict(r) for r in db.execute("SELECT * FROM critiques WHERE task=? ORDER BY rev DESC LIMIT 20",(name,))])

def review(path,root,key,send=request):
    with connection(path) as db:
        db.execute("BEGIN IMMEDIATE")
        job=db.execute("SELECT * FROM critiques WHERE state='pending' ORDER BY created LIMIT 1").fetchone()
        if not job:return
        name,rev=job["task"],job["rev"]
        prefs,_=config(db,name)
        db.execute("UPDATE critiques SET state='running' WHERE task=? AND rev=?",(name,rev))
    def finish(state,text,cost=0,refund=0):
        with connection(path) as db:
            db.execute("UPDATE critiques SET state=?,answer=?,cost=? WHERE task=? AND rev=?",(state,text,cost,name,rev))
            db.execute("UPDATE critic_settings SET spent=spent-? WHERE task=?",(refund,name))
    reserve=0
    try:
        if prefs["mode"]=="off" or time.time()-job["created"]>120:return finish("skip","Проверка устарела")
        secret=key()
        if not secret:return finish("skip","Нет сохранённого ключа Nyxos")
        with connection(path) as db:
            current,info=context(db,name)
            if current!=rev:return finish("skip","Уже есть новая версия")
            data=json.loads(db.execute("SELECT body FROM revisions WHERE project=? AND rev=?",(name,rev)).fetchone()[0])
            prev=db.execute("SELECT answer FROM critiques WHERE task=? AND stage=? AND rev<? ORDER BY rev DESC LIMIT 1",(name,job["stage"],rev)).fetchone()
        if not prefs["technical"]:
            for k in ("tools","recent_failures"):info.pop(k,None)
        if not prefs["requirements"]:info.pop("requirements",None)
        text=redact(json.dumps({k:str(v)[:1200] for k,v in info.items()},ensure_ascii=False))
        blocks=[dict(type="text",text=text+"\nЭтап "+redact(job["stage"])+"\nПредыдущая оценка "+(prev[0][:800] if prev else "—"))]
        frames=data.get("review_frames")
        if prefs["images"] and isinstance(frames,list) and 1<=len(frames)<=4 and all(isinstance(n,str) and n.startswith("renders/") for n in frames):
            import frame_review
            sheet=frame_review.review(root/"exchange",frames)
            blocks.append(dict(type="image",source=dict(type="base64",media_type="image/jpeg",data=sheet["jpeg"])))
        system=SYSTEM+" Ты критик этапа. Специализация "+prefs["role"]+", уровень "+prefs["level"]+". Оцени только текущий этап. Первая строка строго PASS, FIX или UNKNOWN. При доказанном дефекте FIX дай до трёх конкретных замечаний и способ перепроверить. При нехватке данных UNKNOWN укажи нужный тест. Не требуй переделки стиля без оснований. Сверь прежние замечания. Без изображения не оценивай внешний вид. До 140 слов."
        body=dict(model="claude-haiku-5-5",max_tokens=650,system=system,messages=[dict(role="user",content=blocks)])
        hold=500+len((system+blocks[0]["text"]).encode())//10+500*(len(blocks)-1)
        with connection(path) as db:
            changed=db.execute("UPDATE critic_settings SET spent=spent+? WHERE task=? AND prefs=? AND spent+?<=?",(hold,name,json.dumps(prefs),hold,prefs["budget"])).rowcount
        if not changed:return finish("skip","Изменены настройки или недостаточно бюджета")
        reserve=hold
        out=send(secret,body)
        answer=redact("\n".join(b["text"] for b in out["content"] if b.get("type")=="text")).strip()[:2500]
        u=out.get("usage") or {}
        cost=(u["input_tokens"]+5*u["output_tokens"]+9)//10 if all(type(u.get(k))==int and u[k]>=0 for k in ("input_tokens","output_tokens")) else hold
        label=answer.split("\n")[0].strip("* .").lower()
        finish(label if label in ("pass","fix") else "unknown",answer or "Нет оценки",cost,hold-cost)
    except Exception:
        finish("error","Не удалось проверить материалы или получить ответ. Продолжайте самостоятельно.",reserve)

def monitor(path,root,key):
    while True:
        time.sleep(1)
        try:
            if not path.exists():continue
            with connection(path) as db:
                if not db.execute("SELECT 1 FROM sqlite_master WHERE name='critiques'").fetchone():continue
                if not db.execute("SELECT 1 FROM critiques WHERE state IN ('pending','running')").fetchone():continue
                db.execute("UPDATE critiques SET state='error',answer='Проверка прервана' WHERE state='running' AND created<?",(time.time()-150,))
            review(path,root,key)
        except Exception:time.sleep(4)


"""Task mailbox. Only Studio's private pipe may post user instructions."""
import json,re,time,sqlite3
from contextlib import closing

SCHEMA="""
CREATE TABLE IF NOT EXISTS messages(
 seq INTEGER PRIMARY KEY, task TEXT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL,
 created INTEGER NOT NULL, delivered INTEGER, parent INTEGER UNIQUE, nonce TEXT UNIQUE NOT NULL);
CREATE INDEX IF NOT EXISTS conversation ON messages(task,seq);
"""
KINDS=("message","change","urgent","preview","save","pause","continue","stop")
PENDING="SELECT m.* FROM messages m WHERE task=? AND kind NOT IN ('reply','progress','image') AND NOT EXISTS(SELECT 1 FROM messages r WHERE r.parent=m.seq)"
def check(ok):
    if not ok: raise ValueError("Check message, task state and session. Never send secrets.")
def insert(db,name,q,agent=False):
    kind=q["kind"]
    check(kind in (("reply","progress","image") if agent else KINDS))
    body=q.get("text","").strip()
    check(0<len(body)<=2400 and not re.search(r"(?i)MCP-CONNECT|MCP-WEB-V1|BRIDGE_TOKEN|sk-[\w-]{12,}|Bearer\s+\S+|https?://\S+#[\w-]{16,}",body))
    if kind=="image":check(re.fullmatch(r"(?:(?:renders|exports|assets|references)/(?:[\w-]{1,80}/)?)?[\w ()-][\w .()-]*\.(png|jpe?g|webp)",body,re.I))
    parent=q.get("parent") if kind=="reply" else None
    nonce=q["nonce"]
    check(re.fullmatch("[a-f0-9]{24,32}",nonce))
    prev=db.execute("SELECT task,kind,body,parent FROM messages WHERE nonce=?",(nonce,)).fetchone()
    if prev:
        check(tuple(prev)==(name,kind,body,parent))
        return {"ok":True}
    if kind=="reply":
        check(db.execute(PENDING+" AND seq=?",(name,parent)).fetchone())
        db.execute("UPDATE messages SET delivered=coalesce(delivered,?) WHERE seq=?",(time.time(),parent))
    db.execute("INSERT INTO messages(task,kind,body,created,parent,nonce) VALUES(?,?,?,?,?,?)",(name,kind,body,time.time(),parent,nonce))
    return {"ok":True}
def rows(db,name):
    return [dict(r) for r in db.execute(PENDING+" ORDER BY seq LIMIT 20",(name,))]
def inbox(db,name,q):
    if q["op"]=="post":return insert(db,name,q,True)
    items=rows(db,name)
    db.executemany("UPDATE messages SET delivered=coalesce(delivered,?) WHERE seq=?",[(time.time(),m["seq"]) for m in items])
    return [{"id":m["seq"],"kind":m["kind"],"text":m["body"]} for m in items]
def studio(path,q):
    import sessions
    name=q["id"]
    with closing(sqlite3.connect(path)) as db,db:
        db.row_factory=sqlite3.Row
        db.execute("BEGIN IMMEDIATE")
        info=sessions.overview(db,name)
        import coordination
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='editor_bindings'").fetchone():
            if "binding" in q:
                coordination.bind(db,name,q["binding"])
            info["bindings"]=[dict(r) for r in db.execute("SELECT backend,port,target FROM editor_bindings WHERE task=?",(name,))]
        info["changes"]=coordination.evidence(db,name,sessions.checkpoint_time(db,name) or 0)
        if q.get("decision"):
            data=info["data"]
            check(info["rev"]==q.get("rev") and data.get("close_request") in ("finish","block") and data["state"]=="active")
            check(q["decision"] in ("approve","keep"))
            if q["decision"]=="approve":
                check(not rows(db,name))
                db.execute("DELETE FROM editor_bindings WHERE task=?",(name,))
                data["state"]="done" if data["close_request"]=="finish" else "blocked"
                data.pop("close_request")
                db.execute("INSERT INTO revisions VALUES(?,?,?,?,?)",(name,info["rev"]+1,time.time_ns(),data["state"],json.dumps(data)))
            else:
                data.pop("close_request")
                db.execute("UPDATE revisions SET body=? WHERE project=? AND rev=?",(json.dumps(data),name,info["rev"]))
            info=sessions.overview(db,name)
        if q.get("kind"):
            check(info["data"].get("spec") and info["data"]["state"] in ("prepared","active"))
            insert(db,name,q)
        import render_jobs
        from pathlib import Path
        labels = [r[0] for r in db.execute("SELECT label FROM task_renders WHERE task=? ORDER BY created DESC LIMIT 12",(name,))]
        info["renders"]=render_jobs.recent(Path(path).resolve().parent/"exchange",labels) if labels else []
        info["messages"]=[dict(r) for r in db.execute("SELECT * FROM messages WHERE task=? ORDER BY seq DESC LIMIT 150",(name,))][::-1]
        info["pending"]=[r["seq"] for r in rows(db,name)]
        import task_review
        info["continuity"]=task_review.inspect(db,name,info["data"])
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='critic_remarks'").fetchone():
            import critic
            info["critic"]=critic.badge(db,name)
            if info["critic"]:
                info["critic"]["disputes"]=[dict(id=r[0],text=r[1],reason=r[2]) for r in db.execute(
                    "SELECT id,text,objection FROM critic_remarks WHERE task=? AND state='disputed' AND objection!='' ORDER BY id DESC LIMIT 8",(name,))]
                if info["data"].get("visual_set"):
                    critic.frames_store.refresh(db,critic.exchange_root(db),name)
                info["coverage"]=critic.coverage(db,name,info["data"])
        return info

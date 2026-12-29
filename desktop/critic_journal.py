"""Critic storage: settings, check history and the remarks journal. No network, no images."""

import time
import re

MAX_OPEN = 8
MAX_NEW = 5
FAILS_TO_DISPUTE = 2

CRITIQUES = """
CREATE TABLE {name}(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task TEXT, rev INTEGER, stage TEXT, round INTEGER, state TEXT, answer TEXT, cost INTEGER, created REAL,
    frames TEXT DEFAULT '[]', sent INTEGER DEFAULT 0
)
"""
# Columns added over time. Old rows keep the defaults.
EXTRA = dict(
    critic_settings=("warned INTEGER DEFAULT 0",),
    critiques=(
        "frames TEXT DEFAULT '[]'",
        "sent INTEGER DEFAULT 0",
        "trigger_kind TEXT DEFAULT ''",
        "review_model TEXT DEFAULT ''",
        "started_at REAL",
        "progress TEXT DEFAULT ''",
        "remaining TEXT",
        "batch_size INTEGER DEFAULT 8",
        "hashes TEXT",
        "scope TEXT",
        "source_rev INTEGER",
        "elapsed_ms INTEGER",
        "notified INTEGER DEFAULT 1",
        "summary TEXT DEFAULT ''",
        "note TEXT DEFAULT ''",
    ),
)


def _columns(db, table):
    return {r[1] for r in db.execute(f"PRAGMA table_info({table})")}


def ensure(db):
    db.execute("CREATE TABLE IF NOT EXISTS critic_focus(profile TEXT PRIMARY KEY, note TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS critic_settings(task TEXT PRIMARY KEY,prefs TEXT,spent INTEGER DEFAULT 0)")
    cols = _columns(db, "critiques")
    if not cols:
        db.execute(CRITIQUES.format(name="critiques"))
    elif "id" not in cols:
        db.execute("ALTER TABLE critiques RENAME TO critiques_old")
        db.execute(CRITIQUES.format(name="critiques"))
        db.execute(
            "INSERT INTO critiques(task,rev,stage,round,state,answer,cost,created) "
            "SELECT task,rev,stage,round,state,answer,cost,created FROM critiques_old ORDER BY created,rowid"
        )
        db.execute("DROP TABLE critiques_old")
    for table, additions in EXTRA.items():
        have = _columns(db, table)
        for column in additions:
            if column.split()[0] not in have:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {column}")
    db.execute("CREATE INDEX IF NOT EXISTS critiques_task_rev ON critiques(task,rev,id)")
    db.execute(
        """CREATE TABLE IF NOT EXISTS critic_remarks(
        id INTEGER PRIMARY KEY AUTOINCREMENT, task TEXT, text TEXT, how TEXT, frame TEXT, sha TEXT,
        state TEXT DEFAULT 'open', fails INTEGER DEFAULT 0, released REAL, told INTEGER DEFAULT 0,
        check_id INTEGER, created REAL)"""
    )
    for field,default in (("severity","major"),("phase",""),("proof",""),("proof_sha","")):
        if field not in _columns(db,"critic_remarks"):
            db.execute(f"ALTER TABLE critic_remarks ADD COLUMN {field} TEXT DEFAULT '{default}'")
    db.execute("UPDATE critic_remarks SET state='dismissed' WHERE state='open' AND severity='suggestion'")
    if "objection" not in _columns(db, "critic_remarks"):
        db.execute("ALTER TABLE critic_remarks ADD COLUMN objection TEXT DEFAULT ''")
    if "delivered" not in _columns(db, "critic_remarks"):
        db.execute("ALTER TABLE critic_remarks ADD COLUMN delivered REAL")
    db.execute(
        """CREATE TABLE IF NOT EXISTS critic_frames(
        task TEXT, name TEXT, role TEXT, sha TEXT, stamp TEXT, added REAL,
        excluded INTEGER DEFAULT 0, checked INTEGER, PRIMARY KEY(task,name,role))"""
    )


def signature(text):
    # Conservative fallback for paraphrases. Preserve side, numbers and opposite directions.
    tokens = re.findall(r"[a-zа-я0-9]+", text.lower().replace("ё","е"))
    aliases = {"пвд":"пвд","питот":"пвд","длин":"длин","вытянут":"длин","удлин":"длин",
               "корот":"корот","зазор":"щел","щел":"щел","просвет":"щел","пересеч":"пересеч",
               "лев":"лев","прав":"прав","верх":"верх","ниж":"ниж","перед":"перед","задн":"задн"}
    aliases.update({k:k for k in ("носо","антенн","ручк","ножк","кабел","провод","крыл","двер","шланг","стойк","трубк")})
    terms = {next((v for k,v in aliases.items() if word.startswith(k)),word[:6])
             for word in tokens if (len(word)>3 or word in ("пвд","не") or word.isdigit())}
    return terms


def duplicate(a,b):
    directions = {"лев","прав","верх","ниж","перед","задн","длин","корот","не"}
    # A named component and the same dimensional complaint can recur with new measurements.
    features={"пвд","антенн","ручк","ножк","кабел","ремень","провод","крыл","двер","окно","шланг","стойк","трубк"}
    if (a & b & features and a & b & {"длин","корот"}
            and (a & directions)==(b & directions)) :
        return True
    if (a & directions)!=(b & directions):
        return False
    if {w for w in a if w.isdigit()}!={w for w in b if w.isdigit()}:
        return False
    shared = a & b
    return len(shared)>=3 and len(shared)/max(len(a),len(b))>=0.8


def apply(db, task, check_id, trigger, frames, parsed, auto_send):
    """Record one model answer. frames is the ordered result list the model saw."""
    visited = set()
    for item in parsed["old"]:
        if item["id"] in visited:
            continue
        visited.add(item["id"])
        row = db.execute(
            "SELECT * FROM critic_remarks WHERE id=? AND task=? AND state='open'", (item["id"], task)
        ).fetchone()
        if not row:
            continue
        idx=item.get("frame")
        evidence=frames if not idx else frames[idx-1:idx]
        if row["proof_sha"]:
            evidence = [f for f in evidence if f["name"]==row["proof"] and f["sha"]==row["proof_sha"]]
            if not evidence:
                continue
        changed = any(f["sha"] != row["sha"] and f["added"] > row["created"] for f in evidence)
        if item["status"] == "fixed" and changed:
            db.execute("UPDATE critic_remarks SET state='fixed' WHERE id=?", (row["id"],))
            continue
        # "still" counts only when the agent had the remark and then showed something newer.
        released = row["delivered"]
        if (
            item["status"] != "still"
            or trigger == "manual"
            or not changed
            or not released
            or not any(f["added"] > released for f in frames)
        ):
            continue
        fails = row["fails"] + 1
        db.execute(
            "UPDATE critic_remarks SET fails=?,state=?,phase='',told=0,delivered=NULL WHERE id=?",
            (fails, "disputed" if fails >= FAILS_TO_DISPUTE else "open", row["id"]),
        )
    opened = db.execute(
        "SELECT count(*) FROM critic_remarks WHERE task=? AND state='open'", (task,)
    ).fetchone()[0]
    now = time.time()
    def norm(text):
        return " ".join(text.casefold().split()).strip(" .!?")
    existing = {norm(row[0]) for row in db.execute(
        "SELECT text FROM critic_remarks WHERE task=? AND state!='fixed'", (task,)
    )}
    signatures = [signature(t) for t in existing]
    known = {row[0] for row in db.execute("SELECT id FROM critic_remarks WHERE task=? AND state!='fixed'",(task,))}
    available = min(MAX_NEW, MAX_OPEN - opened)
    for item in parsed["new"]:
        if item.get("severity")=="suggestion":
            continue
        key = norm(item["text"])
        if not key or key in existing or available <= 0:
            continue
        terms = signature(key)
        if item.get("duplicate_of") in known or any(duplicate(terms,prior) for prior in signatures):
            continue
        signatures.append(terms)
        existing.add(key)
        available -= 1
        number = item["frame"]
        frame = frames[number - 1] if number and 0 < number <= len(frames) else None
        db.execute(
            "INSERT INTO critic_remarks(task,text,how,frame,sha,released,check_id,created,severity) VALUES(?,?,?,?,?,?,?,?,?)",
            (
                task,
                item["text"],
                item["check"],
                frame["name"] if frame else "",
                frame["sha"] if frame else "",
                now if auto_send else None,
                check_id,
                now,
                item.get("severity","major"),
            ),
        )


def progress(db, task, items, root=None):
    if not isinstance(items,list) or len(items)>MAX_OPEN:
        raise ValueError("Expected critic_progress list")
    for item in items:
        if not isinstance(item,dict) or type(item.get("id"))!=int or item.get("state") not in ("doing","verify","corrected"):
            raise ValueError("Use critic_progress [{id,state:doing|verify|corrected,frame}]")
        proof = item.get("frame","")
        digest = ""
        if proof:
            import critic_frames, hashlib
            if not root or critic_frames.valid(root,proof)!=proof:
                raise ValueError("Missing or invalid proof image in exchange")
            digest = hashlib.sha256((root/proof).read_bytes()).hexdigest()
            if db.execute("SELECT 1 FROM critic_frames WHERE task=? AND sha=? AND (excluded=1 OR role='reference')",(task,digest)).fetchone():
                raise ValueError("Cannot use an excluded image or reference as proof")
        changed = db.execute("""UPDATE critic_remarks SET phase=?,proof=?,proof_sha=? WHERE task=? AND id=?
                      AND state='open' AND delivered IS NOT NULL AND (?='' OR sha!=?)""",
                      (item["state"],proof,digest,task,item["id"],digest,digest))
        if proof and not changed.rowcount:
            raise ValueError("Use new evidence for an open delivered remark")


def object_to(db,task,items):
    if not isinstance(items,list) or len(items)>8:
        raise ValueError("critic_disputes must be a list of up to eight objections")
    for item in items:
        if not isinstance(item,dict) or type(item.get("id"))!=int:
            raise ValueError("Expected remark id")
        reason, evidence = item.get("reason"),item.get("evidence")
        if not all(isinstance(s,str) and 5<=len(s.strip())<=400 for s in (reason,evidence)):
            raise ValueError("Explain why and give concrete evidence, 5–400 characters each")
        db.execute("""UPDATE critic_remarks SET state='disputed',phase='',proof='',proof_sha='',objection=?
                  WHERE task=? AND id=? AND state='open' AND delivered IS NOT NULL""",
                   (reason.strip()+" · "+evidence.strip(),task,item["id"]))


def act(db, task, remark_id, do):
    changes = dict(
        dismiss=("state='dismissed'", ()),
        reopen=("state='open',severity=CASE WHEN severity='suggestion' THEN 'minor' ELSE severity END,phase='',proof='',proof_sha='',fails=0,told=0,delivered=NULL,objection=''", ()),
        release=("released=coalesce(released,?),told=0", (time.time(),)),
    )
    if do not in changes:
        raise ValueError("Неизвестное действие")
    if do == "reopen" and db.execute(
        "SELECT count(*) FROM critic_remarks WHERE task=? AND state='open'", (task,)
    ).fetchone()[0] >= MAX_OPEN:
        raise ValueError("Сначала разберите открытые замечания (до 8)")
    sql, args = changes[do]
    done = db.execute(
        f"UPDATE critic_remarks SET {sql} WHERE id=? AND task=?", (*args, remark_id, task)
    ).rowcount
    if not done:
        raise ValueError("Замечание не найдено")


def for_agent(db, task, only_new=False):
    """Released open remarks. Reading them counts as telling the agent."""
    boundary,earlier=revision_boundary(db,task)
    where = "task=? AND state='open' AND released IS NOT NULL" + (" AND told=0" if only_new else "")
    rows = db.execute(f"SELECT * FROM critic_remarks WHERE {where} ORDER BY CASE severity WHEN 'critical' THEN 0 WHEN 'major' THEN 1 WHEN 'minor' THEN 2 ELSE 3 END,id", (task,)).fetchall()
    db.execute(f"UPDATE critic_remarks SET told=1,delivered=coalesce(delivered,?) WHERE {where}", (time.time(),task))
    return [dict(id=r["id"], severity=r["severity"], **({"scope":"Predates a user change. Verify relevance before editing. Do not restore removed features."} if (r["created"] or 0)<boundary or r["check_id"] in earlier else {}), **({"retry":"Defect persisted after correction. Test the cause, compare a different method against the best version under identical conditions."} if r["fails"] else {}), phase=r["phase"] or "delivered", frame=r["frame"], text=r["text"], check=r["how"]) for r in rows]


def untold(db, task):
    return bool(
        db.execute(
            "SELECT 1 FROM critic_remarks WHERE task=? AND state='open' AND released IS NOT NULL AND told=0 LIMIT 1",
            (task,),
        ).fetchone()
    )


def texts(db, task, *states, limit=12):
    marks = ",".join("?" * len(states))
    rows = db.execute(
        f"SELECT text FROM critic_remarks WHERE task=? AND state IN ({marks}) ORDER BY id DESC LIMIT ?",
        (task, *states, limit),
    )
    return [r[0] for r in rows]


def revision_boundary(db,task):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='messages'").fetchone():return 0,set()
    for stamp,text in db.execute("SELECT created,body FROM messages WHERE task=? AND kind='message' ORDER BY seq DESC LIMIT 40",(task,)):
        if re.search(r"(?i)\b(?:убери(?:те)?|убрать|удал(?:и|ите|ить)|замени(?:те|ть)?|переделай(?:те)?|вместо|отмен(?:и|ить)|оставь без|сделай без|давай без|не надо|не нужно|оставь пустым|remove|replace|instead|discard|no longer|drop)\b",text or ""):
            # Requests can finish after a user correction. Their original input is already frozen.
            earlier={r[0] for r in db.execute("SELECT DISTINCT r.check_id FROM critic_remarks r JOIN critiques c ON c.task=r.task AND c.id=r.check_id WHERE r.task=? AND c.created<? AND r.created>=?",(task,stamp,stamp))}
            return stamp,earlier
    return 0,set()

def listing(db, task):
    boundary,earlier=revision_boundary(db,task)
    rows = db.execute(
        "SELECT r.*,EXISTS(SELECT 1 FROM critic_frames f WHERE f.task=r.task AND f.name=r.frame AND f.role='result' AND (f.sha!=r.sha OR f.excluded)) stale FROM critic_remarks r WHERE task=? ORDER BY "
        "CASE state WHEN 'disputed' THEN 0 WHEN 'open' THEN 1 ELSE 2 END, CASE severity WHEN 'critical' THEN 0 WHEN 'major' THEN 1 WHEN 'minor' THEN 2 ELSE 3 END,id DESC LIMIT 100",
        (task,),
    )
    return [
        dict(
            id=r["id"],
            text=r["text"],
            severity=r["severity"], stale=bool(r["stale"]), prior_scope=(r["created"] or 0)<boundary or r["check_id"] in earlier,
            phase=r["phase"] if r["state"]=="open" else "",
            proof=r["proof"] or "",
            objection=r["objection"] or "",
            check=r["how"],
            frame=r["frame"],
            state=r["state"],
            fails=r["fails"],
            released=r["released"] is not None,
            delivered=bool(r["told"]),
        )
        for r in rows
    ]

"""Critic storage: settings, check history and the remarks journal. No network, no images."""

import time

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
        "hashes TEXT",
        "elapsed_ms INTEGER",
        "notified INTEGER DEFAULT 1",
        "summary TEXT DEFAULT ''",
        "note TEXT DEFAULT ''",
    ),
)


def _columns(db, table):
    return {r[1] for r in db.execute(f"PRAGMA table_info({table})")}


def ensure(db):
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
    if "delivered" not in _columns(db, "critic_remarks"):
        db.execute("ALTER TABLE critic_remarks ADD COLUMN delivered REAL")
    db.execute(
        """CREATE TABLE IF NOT EXISTS critic_frames(
        task TEXT, name TEXT, role TEXT, sha TEXT, stamp TEXT, added REAL,
        excluded INTEGER DEFAULT 0, checked INTEGER, PRIMARY KEY(task,name,role))"""
    )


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
        changed = any(f["sha"] != row["sha"] and f["added"] > row["created"] for f in frames)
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
            "UPDATE critic_remarks SET fails=?,state=?,told=0,delivered=NULL WHERE id=?",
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
    available = min(MAX_NEW, MAX_OPEN - opened)
    for item in parsed["new"]:
        key = norm(item["text"])
        if not key or key in existing or available <= 0:
            continue
        existing.add(key)
        available -= 1
        number = item["frame"]
        frame = frames[number - 1] if number and 0 < number <= len(frames) else None
        db.execute(
            "INSERT INTO critic_remarks(task,text,how,frame,sha,released,check_id,created) VALUES(?,?,?,?,?,?,?,?)",
            (
                task,
                item["text"],
                item["check"],
                frame["name"] if frame else "",
                frame["sha"] if frame else "",
                now if auto_send else None,
                check_id,
                now,
            ),
        )


def act(db, task, remark_id, do):
    changes = dict(
        dismiss=("state='dismissed'", ()),
        reopen=("state='open',fails=0,told=0,delivered=NULL", ()),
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
    where = "task=? AND state='open' AND released IS NOT NULL" + (" AND told=0" if only_new else "")
    rows = db.execute(f"SELECT * FROM critic_remarks WHERE {where} ORDER BY id", (task,)).fetchall()
    db.execute(f"UPDATE critic_remarks SET told=1,delivered=coalesce(delivered,?) WHERE {where}", (time.time(),task))
    return [dict(id=r["id"], frame=r["frame"], text=r["text"], check=r["how"]) for r in rows]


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


def listing(db, task):
    rows = db.execute(
        "SELECT * FROM critic_remarks WHERE task=? ORDER BY "
        "CASE state WHEN 'disputed' THEN 0 WHEN 'open' THEN 1 ELSE 2 END, id DESC LIMIT 100",
        (task,),
    )
    return [
        dict(
            id=r["id"],
            text=r["text"],
            check=r["how"],
            frame=r["frame"],
            state=r["state"],
            fails=r["fails"],
            released=r["released"] is not None,
            delivered=bool(r["told"]),
        )
        for r in rows
    ]

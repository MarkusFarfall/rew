"""Local task routing, durable job ownership and recovery evidence."""
from contextlib import closing
import json
import ntpath
import re
import sqlite3
import threading
import time
from urllib.parse import urlsplit

SCHEMA = """
CREATE TABLE IF NOT EXISTS job_tasks(id TEXT PRIMARY KEY, task TEXT NOT NULL, accepted INTEGER, ended INTEGER);
CREATE TABLE IF NOT EXISTS babylon_events(receipt INTEGER PRIMARY KEY, subject TEXT);
CREATE INDEX IF NOT EXISTS jobs_by_task ON job_tasks(task,accepted);
CREATE TABLE IF NOT EXISTS editor_bindings(task TEXT, backend TEXT, port INTEGER, target TEXT,
 PRIMARY KEY(task,backend), UNIQUE(backend,port));
"""
_locks = {}
_guard = threading.Lock()


def lock(backend, port):
    with _guard:
        return _locks.setdefault((backend, port), threading.Lock())


def owner(db, run):
    if not run:
        return ""
    row = db.execute("SELECT task FROM runs WHERE id=?", (run,)).fetchone()
    if not row:
        raise ValueError("Unknown run. Resume the task.")
    return row[0]


def bind(db, task, prefs):
    backend = prefs.get("backend")
    port = prefs.get("port")
    target = prefs.get("target","").strip()
    if backend not in ("unity","blender") or type(port) != int or port and not 1024 <= port <= 65535:
        raise ValueError("Проверьте редактор и номер порта MCP")
    if target:
        if not re.fullmatch(r'[a-zA-Z]:[\\/][^:*?"<>|\x00-\x1f]+', target):
            raise ValueError("Укажите полный локальный путь")
        target = ntpath.normpath(target)
        if backend == "blender" and not target.lower().endswith(".blend"):
            raise ValueError("Укажите файл .blend")
    if db.execute("SELECT 1 FROM receipts r JOIN runs s ON r.run=s.id WHERE r.status='running' AND s.task=?", (task,)).fetchone():
        raise ValueError("Дождитесь завершения операции")
    db.execute("DELETE FROM editor_bindings WHERE task=? AND backend=?", (task,backend))
    if port:
        try:
            db.execute("INSERT INTO editor_bindings VALUES(?,?,?,?)", (task,backend,port,target))
        except sqlite3.IntegrityError:
            raise ValueError("Порт закреплён за другой задачей. Освободите его в её диагностике.") from None


def route(path, run, backend, default_url):
    with closing(sqlite3.connect(path)) as db:
        task = owner(db,run)
        item = db.execute("SELECT port,target FROM editor_bindings WHERE task=? AND backend=?", (task,backend)).fetchone()
        default = urlsplit(default_url)
        port = item[0] if item else default.port or 80
        if db.execute("SELECT 1 FROM editor_bindings WHERE backend=? AND port=? AND task!=?", (backend,port,task)).fetchone():
            raise ValueError("Editor reserved for another task. Check Studio diagnostics.")
        url = default if port == (default.port or 80) else urlsplit(f"http://127.0.0.1:{port}")
        return url, item[1] if item else ""


def protect(body, backend, target):
    if not target or not body:
        return body
    msg = json.loads(body)
    if msg.get("method") != "tools/call":
        return body
    params = msg["params"]
    name = params["name"]
    if name in ("get_scene_info","get_object_info","read_console","get_editor_state","get_project_info"):
        return body
    args = params.get("arguments",{})
    code = args.get("code")
    if not isinstance(code,str) or name != {"blender":"execute_blender_code","unity":"execute_code"}[backend]:
        raise ValueError("Path guard active. Use guarded editor code or change the binding in Studio.")
    if backend == "blender":
        check = ("import bpy as _bridge_bpy, os as _bridge_os\n"
                 "if _bridge_os.path.normcase(_bridge_os.path.normpath(_bridge_bpy.data.filepath)) != "
                 f"_bridge_os.path.normcase({target!r}): raise RuntimeError('Bridge: different blend file')\n")
        args["code"] = check + "exec(" + repr(code) + ",globals(),locals())"
    else:
        if ntpath.basename(target).casefold() != "assets":
            target = ntpath.join(target,"Assets")
        check = ('if (!System.String.Equals(System.IO.Path.GetFullPath(UnityEngine.Application.dataPath),'
                 + '@"' + target + '",System.StringComparison.OrdinalIgnoreCase)) '
                 'throw new System.InvalidOperationException("Bridge: different Unity project");\n')
        prefix = re.match(r'(?:\s*using\s+[\w.]+\s*;)*',code).end()
        args["code"] = code[:prefix] + "\n" + check + code[prefix:]
    return json.dumps(msg, ensure_ascii=False).encode()


def evidence(db, task, checkpoint):
    counts = dict(db.execute("""SELECT r.status,count(*) FROM receipts r JOIN runs s ON s.id=r.run
                     WHERE s.task=? AND r.started>? GROUP BY r.status""", (task,checkpoint)))
    result = dict(calls=sum(counts.values()), statuses=counts, files=[], images=0, jobs=[])
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "file_observations" in tables:
        result["files"] = [dict(r) for r in db.execute("""SELECT path,bytes,modified FROM file_observations
            WHERE task=? AND modified>? ORDER BY modified DESC LIMIT 32""", (task,checkpoint))]
        result["images"] = db.execute("""SELECT count(*) FROM file_observations WHERE task=? AND modified>?
            AND lower(substr(path,-4)) IN ('.jpg','.png','webp','jpeg')""",(task,checkpoint)).fetchone()[0]
    if {"jobs","job_tasks"} <= tables:
        result["jobs"] = [dict(r) for r in db.execute("""SELECT j.id,j.tool,j.status,t.accepted,t.ended
            FROM job_tasks t JOIN jobs j ON j.id=t.id WHERE t.task=? AND
            (coalesce(t.ended,t.accepted)>? OR j.status IN ('running','accepted','unknown'))
            ORDER BY j.status IN ('running','accepted') DESC,t.accepted DESC LIMIT 20""",(task,checkpoint))]
    if "babylon_events" in tables:
        result["babylon"]=babylon_memory(db,task,checkpoint)
    result["verify_before_retry"] = bool(counts.get("unknown") or counts.get("running") or result["files"] or result["jobs"])
    return result


def babylon_memory(db,task,checkpoint):
    # Tool results describe attempts. Never mark requirements as complete from these.
    rows=db.execute('''SELECT r.id,r.tool,r.status,e.subject,r.started FROM receipts r
        JOIN runs s ON r.run=s.id JOIN babylon_events e ON e.receipt=r.id
        WHERE s.task=? AND (r.started>? OR r.ended>? OR r.status='running')
        ORDER BY r.id DESC LIMIT 40''',(task,checkpoint,checkpoint))
    events=[dict(r) for r in rows]
    return dict(events=events,save_returned=any(e["tool"]=="babylon.save_scene" and e["status"]=="returned" for e in events),
                note="Observed calls only. Check editor state, saved files and pending jobs before repeating work.")

"""Durable project revisions and at-most-once editor jobs."""
import hashlib
import json
import re
import sqlite3
import sessions
import threading
import time
import urllib.request
from contextlib import closing

MAX = 256 * 1024
_babylon_lane = threading.Lock()


def check(ok, reason="invalid request"):
    if not ok:
        raise ValueError(reason)


def key(value):
    check(isinstance(value, str) and re.fullmatch(r"[\w-]{1,80}", value), "invalid ID")
    return value


import coordination

class Journal:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript(sessions.SCHEMA)
            db.executescript("""
            CREATE TABLE IF NOT EXISTS revisions (
              project TEXT, rev INTEGER, ts INTEGER, state TEXT, body TEXT,
              PRIMARY KEY(project,rev));
            CREATE TABLE IF NOT EXISTS jobs (
              id TEXT PRIMARY KEY, backend TEXT, tool TEXT, fingerprint TEXT,
              ts INTEGER, status TEXT, result TEXT);
            UPDATE jobs SET status='unknown' WHERE status IN ('accepted','running');
            """)

    def dispatch(self, q, execute=None):
        op = q.get("op")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            # A response with Content-Length can reach the client just before the proxy
            # commits its receipt. Wait outside the write transaction, bounded to 200 ms.
            if (q.get("technical_scope") or op in ("mark","finish")) and isinstance(q.get("run"),str):
                deadline=time.monotonic()+.20
                while time.monotonic()<deadline and db.execute(
                    "SELECT 1 FROM receipts WHERE id=(SELECT MAX(id) FROM receipts WHERE run=?) AND status='running'",(q["run"],)
                ).fetchone():
                    time.sleep(.01)
            db.execute("BEGIN IMMEDIATE")
            if op == "projects":
                return [dict(r) for r in db.execute(
                    "SELECT project,max(rev) rev,ts,state,substr(json_extract(body,'$.task'),1,120) title FROM revisions GROUP BY project ORDER BY ts DESC LIMIT 500")]
            task = coordination.owner(db,q.get("run")) if op in ("submit","jobs","result") else ""
            if op == "jobs":
                return [dict(r) for r in db.execute(
                    "SELECT j.id,backend,tool,ts,status FROM jobs j LEFT JOIN job_tasks t ON t.id=j.id WHERE coalesce(t.task,'')=? ORDER BY ts DESC LIMIT 100",(task,))]
            name = key(q.get("id"))
            if op in sessions.OPS:
                return sessions.dispatch(db,name,q)
            if op in ("history", "load", "save"):
                if op == "history":
                    return [dict(r) for r in db.execute(
                        "SELECT rev,ts,state FROM revisions WHERE project=? ORDER BY rev DESC LIMIT 100", (name,))]
                rev = q.get("rev")
                check(rev is None or type(rev) is int and 0 <= rev <= 2**31)
                row = db.execute("SELECT rev,body,ts FROM revisions WHERE project=? AND (? IS NULL OR rev=?) ORDER BY rev DESC LIMIT 1",
                                 (name, rev if op == "load" else None, rev)).fetchone()
                if op == "load":
                    check(row, "revision not found")
                    return dict(rev=row["rev"], ts=row["ts"], data=json.loads(row["body"]))
                data = q.get("data")
                check(isinstance(data, dict) and data.get("state") in ("active", "blocked", "done"))
                for field in ("task", "next", "verified"):
                    check(isinstance(data.get(field), str) and data[field].strip(), "missing " + field)
                body = json.dumps(data, sort_keys=True)
                current = row["rev"] if row else 0
                if row and current == rev + 1 and body == row["body"]:
                    return dict(rev=current)
                check(not row or "spec" not in json.loads(row["body"]), "Use session commands for this task")
                check(current == rev, f"revision conflict, load current revision {current}")
                db.execute("INSERT INTO revisions VALUES(?,?,?,?,?)",
                           (name, rev+1, time.time_ns(), data["state"], body))
                return dict(rev=rev+1)
            row = db.execute("SELECT * FROM jobs WHERE id=?", (name,)).fetchone()
            if row:
                bound = db.execute("SELECT task FROM job_tasks WHERE id=?", (name,)).fetchone()
                check((bound[0] if bound else "") == task, "ID belongs to another task")
            if op == "result":
                check(row, "unknown job ID")
                return dict(status=row["status"], tool=row["tool"], result=json.loads(row["result"]))
            check(op == "submit")
            tool = q.get("tool")
            args = q.get("args")
            check(isinstance(tool, str) and re.fullmatch(r"(blender|unity|babylon)\.[\w-]{1,128}", tool))
            check(isinstance(args, dict))
            signature = hashlib.sha256(json.dumps([tool,args],sort_keys=True).encode()).hexdigest()
            if row:
                check(row["fingerprint"] == signature, "ID in use for another command")
                return dict(id=name, status=row["status"])
            backend = tool.split(".")[0]
            if backend=="babylon" and task:
                previous=db.execute("""SELECT j.id,j.status FROM jobs j JOIN job_tasks t ON t.id=j.id
                    WHERE t.task=? AND j.fingerprint=? AND j.status!='failed' ORDER BY j.ts DESC LIMIT 1""",(task,signature)).fetchone()
                if previous and (previous["status"] in ("accepted","running") or
                    (not q.get("fresh") and tool!="babylon.get_screenshot" and
                     (previous["status"]=="unknown" or tool in ("babylon.import_asset","babylon.instantiate_mesh_asset","babylon.delete_node","babylon.create_script","babylon.attach_script")))):
                    return dict(id=previous["id"],status=previous["status"],existing=True)
            if task:
                check(db.execute("SELECT id FROM runs WHERE task=? ORDER BY started DESC LIMIT 1",(task,)).fetchone()[0]==q["run"],"Inactive session")
            check(db.execute("SELECT count(*) FROM jobs WHERE status IN ('accepted','running')").fetchone()[0]<16,"Queue full")
            now=time.time_ns()
            db.execute("INSERT INTO job_tasks VALUES(?,?,?,NULL)",(name,task,now))
            db.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?)",
                       (name,backend,tool,signature,now,"accepted" if task else "running","null"))
        threading.Thread(target=self.worker,args=(name, execute, tool, args),daemon=True).start()
        return dict(id=name,status="accepted" if task else "running")

    def worker(self, name, execute, tool, args):
        try:
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("UPDATE jobs SET status='running' WHERE id=?",(name,))
            if tool.startswith("babylon."):
                with _babylon_lane:
                    result=execute(tool,args)
                if tool=="babylon.get_screenshot":
                    import babylon_ops
                    result=babylon_ops.save_image(self.path.parent/"exchange",result)
            else:
                result = execute(tool,args)
            payload = result.get("structuredContent")
            failed = result.get("isError") or isinstance(payload,dict) and payload.get("success") is False
            status = "failed" if failed else "returned"
            body = json.dumps(result)
            if len(body) > MAX:
                body = '{"omitted":"large response, verify exported file or scene"}'
        except Exception as exc:
            status = "unknown"
            body = json.dumps({"reason":type(exc).__name__, "action":"inspect editor before any retry"})
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE job_tasks SET ended=? WHERE id=?",(time.time_ns(),name))
            db.execute("UPDATE jobs SET status=?,result=? WHERE id=?", (status,body,name))


def serve(handler, journal):
    import mcp
    token = handler.cfg["token"]
    port = handler.server.server_address[1]

    def execute(tool,args):
        backend, action = tool.split(".",1)
        client = mcp.MCPClient(f"http://127.0.0.1:{port}", token, backend)
        client.run_id=q.get("run")
        if backend=="babylon":client.rpc_timeout=420
        client.ready = False
        client._save_session = lambda sid: setattr(client,"session_id",sid)
        result = client.rpc("tools/call", {"name":action,"arguments":args})
        check(token not in json.dumps(result))
        return result

    try:
        handler.connection.settimeout(30)
        n = int(handler.headers.get("Content-Length",0))
        check(0 < n <= MAX)
        q = json.loads(handler.rfile.read(n))
        check(isinstance(q,dict))
        raw = json.dumps(q,ensure_ascii=False)
        check(token not in raw and not re.search(r"(?:MCP-CONNECT|MCP-WEB-V1)\s+https?://|BRIDGE_TOKEN=",raw,re.I),
              "remove credentials")
        if q.get("op") in sessions.OPS:
            check(not re.search(r"(?i)(?:bearer\s+|(?:api[_-]?key|password|token)\s*[:=]\s*)[\w.-]{6,}",raw),"remove secrets before saving")
        if q.get("op")=="web":
            import web_project
            try:
                return handler._json(200,web_project.dispatch(journal.path,q))
            except (OSError,KeyError,AttributeError,IndexError):
                raise ValueError("Web project or parameters unavailable. Check web overview.") from None
        if q.get("op") in ("outputs","deliver"):
            import output_policy
            try:
                if q["op"]=="deliver":
                    result=output_policy.deliver(journal.path.parent,q.get("id"),q.get("name"))
                else:
                    result=output_policy.outputs(journal.path.parent,q.get("id"),q.get("prepare") is True)
            except (OSError,RuntimeError):
                raise ValueError("Output folder unavailable. Do not substitute another disk.")
        else:
            if q.get("op")=="folder" and q.get("run") and q.get("render_id"):
                sessions.track_render(journal,q["run"],q["render_id"],retry=q.get("retry") is True)
                if q.get("retry") is True:
                    return handler._json(200,dict(owned=True,folder=str(journal.path.parent/"exchange")))
            result = str(journal.path.parent / "exchange") if q.get("op")=="folder" else journal.dispatch(q,execute)
    except (ValueError,TypeError) as exc:
        return handler._json(400,{"error":str(exc)})
    except sqlite3.Error:
        return handler._json(503,{"error":"journal unavailable"})
    handler._json(200,result)


def request(base,token,q,redirect):
    req = urllib.request.Request(base.rstrip("/")+"/work",data=json.dumps(q).encode(),
        headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
    quick=q.get("critic_rev") or q.get("technical_scope")
    for delay in ((0,) if quick else (0,1,3,6)):
        time.sleep(delay)
        try:
            with urllib.request.build_opener(redirect()).open(req, timeout=3 if quick else 15) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            if exc.code not in (502,503,504,524):
                raise ValueError(f"HTTP {exc.code}: "+exc.read(300).decode(errors="replace")) from None
        except (OSError,ValueError):
            pass
    raise ValueError("connection lost, reconnect and inspect history or job ID")


def cli(base,token,args,redirect,read,run=None):
    match args:
        case ["projects" | "jobs" as op]:
            q = dict(op=op)
        case ["load" | "history" | "result" | "wait" as op,name]:
            q = dict(op="result" if op=="wait" else op,id=name)
        case ["load",name,rev]:
            q = dict(op="load",id=name,rev=int(rev))
        case ["save",name,rev,data]:
            q = dict(op="save",id=name,rev=int(rev),data=read(data))
        case ["submit",name,tool,data]:
            q = dict(op="submit",id=name,tool=tool,args=read(data),run=run)
        case _:
            raise ValueError("work projects | save ID REV @file | load ID [REV] | history ID | submit ID editor.tool @args | jobs | result ID | wait ID")
    if q["op"] in ("result","jobs"):q["run"]=run
    deadline = time.monotonic()+210
    while True:
        result = request(base,token,q,redirect)
        if args[0] != "wait" or result["status"] not in ("running","accepted") or time.monotonic() >= deadline:
            break
        time.sleep(2)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if isinstance(result,dict) and (result.get("status") in ("failed","unknown") or
                                    args[0]=="wait" and result["status"] in ("running","accepted")):
        raise SystemExit(1)

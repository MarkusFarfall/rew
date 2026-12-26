"""Bridge 8. Task revisions store facts. Operation receipts are never proof of completion."""

from contextlib import closing
import json
import re
import secrets
import sqlite3
import time

import dialog
SCHEMA = dialog.SCHEMA + """
CREATE TABLE IF NOT EXISTS runs (
 id TEXT PRIMARY KEY, task TEXT NOT NULL, started INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS task_runs ON runs(task,started);
CREATE TABLE IF NOT EXISTS receipts (
 id INTEGER PRIMARY KEY, run TEXT NOT NULL, tool TEXT NOT NULL,
 started INTEGER NOT NULL, status TEXT NOT NULL, ended INTEGER);
CREATE INDEX IF NOT EXISTS by_run ON receipts(run,id);
UPDATE receipts SET status='unknown' WHERE status='running';
"""
OPS = {"inbox","post","prepare", "begin", "resume", "summary", "mark", "finish", "block"}


def require(test, reason):
    if not test:
        raise ValueError(reason)


def latest(db, name, rev=None):
    return db.execute(
        "SELECT rev,body FROM revisions WHERE project=? AND (? IS NULL OR rev=?) ORDER BY rev DESC LIMIT 1",
        (name, rev, rev),
    ).fetchone()


def overview(db, name, run=None):
    row = latest(db, name)
    require(row, "task not found")
    result = dict(id=name, rev=row["rev"], data=json.loads(row["body"]))
    recent = db.execute(
        "SELECT id,started FROM runs WHERE task=? ORDER BY started DESC LIMIT 1",
        (name,),
    ).fetchone()
    if recent:
        result["elapsed_minutes"] = round(
            (time.time_ns() - recent["started"]) / 60e9, 1
        )
        result["recent_calls"] = [
            dict(r)
            for r in db.execute(
                """SELECT tool,receipts.started,status,ended FROM receipts JOIN runs ON runs.id=receipts.run
            WHERE runs.task=? ORDER BY receipts.id DESC LIMIT 24""",
                (name,),
            )
        ]
    if run:
        result["run"] = run
    return result


def dispatch(db, name, q):
    op = q["op"]
    row = latest(db, name)
    if op == "summary":
        return overview(db, name)
    spec = q.get("spec")
    if op in ("prepare", "begin"):
        require(
            isinstance(spec, dict)
            and isinstance(spec.get("task"), str)
            and spec["task"].strip()
            and spec.get("history") is True
            and spec.get("mode") != "audit",
            "explicit history permission required",
        )
        require(len(json.dumps(spec)) < 96000, "shorten task")
        parent = spec.get("source")
        if parent:
            require(
                isinstance(parent, dict)
                and type(parent.get("rev")) is int
                and parent.get("id") != name
                and latest(db, parent.get("id"), parent["rev"]),
                "source revision missing",
            )
        if not row:
            data = dict(
                task=spec["task"],
                spec=spec,
                state="prepared",
                verified="—",
                next="Осмотреть сцену",
                files=[],
            )
            db.execute(
                "INSERT INTO revisions VALUES(?,?,?,?,?)",
                (name, 1, time.time_ns(), "prepared", json.dumps(data)),
            )
            row = latest(db, name)
        require(
            json.loads(row["body"]).get("spec") == spec,
            "ID conflict; existing work was not modified",
        )
        if op == "prepare":
            return dict(rev=row["rev"])
    require(row, "unknown task")
    data = json.loads(row["body"])
    run = q.get("run", "")
    require(isinstance(run, str) and re.fullmatch("[a-f0-9]{32}", run), "missing run")
    if op in ("begin", "resume"):
        existing = db.execute("SELECT task FROM runs WHERE id=?", (run,)).fetchone()
        if existing:
            require(existing["task"] == name, "run mismatch")
            return overview(db, name, run)
        require(data["state"] != "done", "completed task: create a follow-up instead")
        db.execute("INSERT INTO runs VALUES(?,?,?)", (run, name, time.time_ns()))
        data["state"] = "active"
    else:
        current = db.execute(
            "SELECT id FROM runs WHERE task=? ORDER BY started DESC LIMIT 1", (name,)
        ).fetchone()
        require(current and current[0] == run, "a different session has taken over")
        if op in ("post","inbox"):
            require(data["state"]=="active","session closed")
            return dialog.inbox(db,name,q)
        if op in ("finish","block"):
            require(not dialog.rows(db,name),"Unanswered Studio messages. Run session inbox and session reply ID TEXT before closing.")
        if data.get("last_update") == q.get("update") and q.get("update"):
            return overview(db, name)
        require(
            row["rev"] == q.get("rev") and data["state"] == "active",
            "stale revision, inspect session status",
        )
        update = q.get("data")
        require(isinstance(update, dict), "expected JSON object")
        for field in ("verified", "next"):
            require(
                isinstance(update.get(field), str) and update[field].strip(),
                "missing " + field,
            )
        for field in (
            "verified",
            "next",
            "files",
            "requirements",
            "decisions",
            "issues",
            "scene",
            "skills",
            "checkpoints",
        ):
            if field in update:
                data[field] = update[field]
        data["last_update"] = q.get("update")
        data["state"] = {"mark": "active", "finish": "done", "block": "blocked"}[op]
    body = json.dumps(data)
    require(len(body) < 200000, "shorten progress")
    db.execute(
        "INSERT INTO revisions VALUES(?,?,?,?,?)",
        (name, row["rev"] + 1, time.time_ns(), data["state"], body),
    )
    return overview(db, name, run if op in ("begin", "resume") else None)


def record(journal, run, backend, body):
    if not run:
        return
    msg = json.loads(body)
    if msg.get("method") not in ("tools/call", "resources/read"):
        return
    tool = msg.get("params", {}).get("name", "resource")
    if not isinstance(tool, str) or not re.fullmatch(r"[\w.-]{1,90}", tool):
        tool = "other"
    with closing(sqlite3.connect(journal.path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            """SELECT id,task FROM runs WHERE task=(SELECT task FROM runs WHERE id=?)
                       ORDER BY started DESC LIMIT 1""",
            (run,),
        ).fetchone()
        require(row and row[0] == run, "inactive run, check session status")
        require(
            json.loads(latest(db, row[1])[1])["state"] == "active", "closed session"
        )
        return db.execute(
            "INSERT INTO receipts(run,tool,started,status) VALUES(?,?,?,?)",
            (run, backend + "." + tool, time.time_ns(), "running"),
        ).lastrowid


def settle(journal, receipt, raw, http, complete):
    import mcp

    state = "unknown"
    if http >= 400:
        state = "failed"
    elif complete:
        try:
            msg = mcp.parse_body(raw.decode()) or {}
            res = msg.get("result") or {}
            payload = res.get("structuredContent")
            if (
                msg.get("error")
                or res.get("isError")
                or isinstance(payload, dict)
                and payload.get("success") is False
            ):
                state = "failed"
            elif "result" in msg:
                state = "returned"
        except Exception:
            pass
    with closing(sqlite3.connect(journal.path)) as db, db:
        db.execute(
            "UPDATE receipts SET status=?,ended=? WHERE id=?",
            (state, time.time_ns(), receipt),
        )


def cli(args, path, send, read):
    local = json.loads(path.read_text()) if path.exists() else {}
    if args and args[0] in ("inbox","reply","progress","image"):
        require(local.get("run"),"no session selected")
        op=args[0]
        q=dict(op="inbox" if op=="inbox" else "post",kind=op,**local,nonce=secrets.token_hex(12))
        if op=="reply":
            require(len(args)>=3,"session reply NUMBER TEXT")
            q["parent"]=int(args[1])
        q["text"]=" ".join(args[2:] if op=="reply" else args[1:])
        return print(json.dumps(send(q),ensure_ascii=False))
    match args:
        case ["begin", name, source]:
            q = dict(op="begin", id=name, spec=read(source), run=secrets.token_hex(16))
        case ["resume", name]:
            q = dict(op="resume", id=name, run=secrets.token_hex(16))
        case ["status" | "elapsed" | "requirements" | "artifacts"]:
            q = dict(op="summary", id=local.get("id"))
        case ["mark" | "finish" | "block" as op, source]:
            q = dict(op=op, **local, data=read(source), update=secrets.token_hex(12))
        case ["off"]:
            path.unlink(missing_ok=True)
            return
        case _:
            raise ValueError(
                "session begin ID @spec.json | resume ID | status | mark/finish/block @progress.json | off"
            )
    require(q["id"], "no session selected")
    response = send(q)
    run = response.pop("run", local.get("run"))
    if q["op"] in ("finish", "block"):
        path.unlink(missing_ok=True)
    else:
        pending = path.with_suffix(".tmp")
        pending.write_text(json.dumps(dict(id=q["id"], rev=response["rev"], run=run)))
        pending.replace(path)
    print(json.dumps(response, ensure_ascii=False, indent=2))

"""Read a consistent project checkpoint without claiming messages or reviews."""
from contextlib import closing
import json
import sqlite3
import coordination
import dialog
import sessions
import task_review


def snapshot(path, project):
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as db:
        db.row_factory=sqlite3.Row
        db.execute("BEGIN")
        row=sessions.latest(db,project)
        if not row:
            raise ValueError("Работа не найдена")
        data=json.loads(row["body"])
        status=task_review.inspect(db,project,data)
        checkpoint=sessions.checkpoint_time(db,project) or 0
        calls=[dict(r) for r in db.execute("""
            SELECT tool,status,count(*) AS n FROM receipts JOIN runs ON runs.id=receipts.run
            WHERE runs.task=? AND receipts.started>? GROUP BY tool,status
            ORDER BY CASE status WHEN 'unknown' THEN 0 WHEN 'running' THEN 1 WHEN 'failed' THEN 2 ELSE 3 END,
            max(receipts.id) DESC LIMIT 24""",(project,checkpoint))]
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        reviews=[]
        if {"critic_settings","critic_remarks"}<=tables:
            pref=db.execute("SELECT prefs FROM critic_settings WHERE task=?",(project,)).fetchone()
            try:
                mode=json.loads(pref[0]).get("mode") if pref else None
            except (ValueError,TypeError,AttributeError):
                mode=None
            if mode and mode!="off":
                reviews=[dict(r) for r in db.execute("""SELECT id,text,how FROM critic_remarks
                    WHERE task=? AND state='open' AND released IS NOT NULL ORDER BY id DESC LIMIT 16""",(project,))]
        observed=coordination.babylon_memory(db,project,checkpoint) if "babylon_events" in tables else None
        return dict(babylon=observed,rev=row["rev"],data=data,review=status,calls=calls,remarks=reviews,
                    pending=[dict(seq=m["seq"],body=m["body"]) for m in dialog.rows(db,project)])

"""Bridge 8. Task revisions store facts. Operation receipts are never proof of completion."""

from contextlib import closing
import json
import re
import secrets
import sqlite3
import time

import dialog
import coordination
import qa_checks
SCHEMA = qa_checks.SCHEMA + coordination.SCHEMA + dialog.SCHEMA + """
CREATE TABLE IF NOT EXISTS runs (
 id TEXT PRIMARY KEY, task TEXT NOT NULL, started INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS task_runs ON runs(task,started);
CREATE TABLE IF NOT EXISTS task_renders (
 label TEXT PRIMARY KEY, task TEXT NOT NULL, created INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS task_job ON task_renders(task,created);
CREATE TABLE IF NOT EXISTS receipts (
 id INTEGER PRIMARY KEY, run TEXT NOT NULL, tool TEXT NOT NULL,
 started INTEGER NOT NULL, status TEXT NOT NULL, ended INTEGER);
CREATE INDEX IF NOT EXISTS by_run ON receipts(run,id);
CREATE TABLE IF NOT EXISTS studio_events(receipt INTEGER PRIMARY KEY,editor TEXT,kind TEXT,outcome TEXT,filename TEXT);
CREATE TRIGGER IF NOT EXISTS cleanup_studio_events AFTER DELETE ON receipts
BEGIN
    DELETE FROM studio_events WHERE receipt=OLD.id;
END;
-- Older builds reused receipt numbers after deletion. Do not attribute stale
-- backups to another editor, scene queries or the bridge's read-only QA probes.
DELETE FROM studio_events WHERE NOT EXISTS (
    SELECT 1 FROM receipts r WHERE r.id=studio_events.receipt
      AND substr(r.tool,1,length(editor)+1)=editor||'.'
      AND (editor!='blender' OR r.tool='blender.execute_blender_code')
) OR receipt IN (SELECT receipt FROM technical_receipts);
CREATE TABLE IF NOT EXISTS review_tips(
 task TEXT NOT NULL, kind TEXT NOT NULL, run TEXT NOT NULL, anchor INTEGER NOT NULL,
 PRIMARY KEY(task,kind));
CREATE TABLE IF NOT EXISTS diagnostics(receipt INTEGER PRIMARY KEY,http INTEGER,reason TEXT,request_bytes INTEGER);
UPDATE receipts SET status='unknown' WHERE status='running';
"""
OPS = {"inbox","post","prepare", "begin", "resume", "summary", "handoff", "mark", "finish", "block"}


def require(test, reason):
    if not test:
        raise ValueError(reason)


def latest(db, name, rev=None):
    return db.execute(
        "SELECT rev,body FROM revisions WHERE project=? AND (? IS NULL OR rev=?) ORDER BY rev DESC LIMIT 1",
        (name, rev, rev),
    ).fetchone()


def track_render(journal, run, label, retry=False):
    """Record intent before calling Blender. This is not a success receipt."""
    require(isinstance(label,str) and re.fullmatch(r"job-[a-f0-9]{16}",label),"bad job ID")
    with closing(sqlite3.connect(journal.path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT task FROM runs WHERE id=?", (run,)).fetchone()
        require(row and db.execute("SELECT id FROM runs WHERE task=? ORDER BY started DESC LIMIT 1",
                                  row).fetchone()[0] == run, "Session changed. Resume before rendering.")
        require(db.execute("SELECT state FROM revisions WHERE project=? ORDER BY rev DESC LIMIT 1",row).fetchone()[0]=="active","session closed")
        if retry:
            require(db.execute("SELECT task FROM task_renders WHERE label=?", (label,)).fetchone()==row,"Unknown render for this task")
            return
        db.execute("INSERT OR IGNORE INTO task_renders VALUES(?,?,?)", (label,row[0],time.time_ns()))
        require(db.execute("SELECT task FROM task_renders WHERE label=?", (label,)).fetchone()==row,"Job ID already used")


def recent_scans(db,name,after):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='technical_receipts'").fetchone():return {}
    recent={}
    for editor in qa_checks.CODE:
        row=db.execute("""SELECT t.report,r.ended,r.id,r.run FROM technical_receipts t JOIN receipts r ON r.id=t.receipt
            JOIN runs s ON s.id=r.run WHERE s.task=? AND t.editor=? AND r.ended>? AND t.report IS NOT NULL
            ORDER BY r.id DESC LIMIT 1""",(name,editor,after or 0)).fetchone()
        if row:
            report=json.loads(row[0])
            latest_call=qa_checks.timeline(db,row[3],editor)
            report.update(stale=not latest_call or latest_call[0]!=row[2])
            item=qa_checks.concise(dict(task=json.loads(latest(db,name)["body"]).get("task",""),technical={editor:report}))[editor]
            item["at"]=row[1]
            recent[editor]=item
    return recent

def recovery(db, name):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('task_renders','file_observations')")}
    jobs = []
    files = []
    if "task_renders" in tables:
        jobs = [r[0] for r in db.execute("SELECT label FROM task_renders WHERE task=? ORDER BY created DESC LIMIT 6",(name,))]
    if "file_observations" in tables:
        files = [dict(r) for r in db.execute(
            "SELECT path,bytes,modified FROM file_observations WHERE task=? ORDER BY modified DESC LIMIT 24", (name,))]
    scans=recent_scans(db,name,checkpoint_time(db,name))
    if jobs or files or scans:
        return dict(files=files,render_ids=jobs,scans=scans,
                    note="Observed files may be incomplete. Check paths and timestamps. Inspect blender jobs ID before retrying. IDs include attempted snapshots.")
    return None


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
    if result["data"].get("close_request"):
        stamp = db.execute("SELECT ts FROM revisions WHERE project=? AND rev=?", (name,row["rev"])).fetchone()[0]
        changed = db.execute("""SELECT 1 FROM receipts r JOIN runs s ON s.id=r.run
            WHERE s.task=? AND r.started>? AND (r.tool IN ('blender.execute_blender_code','unity.execute_code','unity.execute_menu_item')
            OR r.tool LIKE 'unity.manage_%') LIMIT 1""",(name,stamp)).fetchone()
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='file_observations'").fetchone():
            output = db.execute("SELECT path,modified FROM file_observations WHERE task=? AND modified>? ORDER BY modified DESC LIMIT 64",(name,stamp)).fetchall()
            images = [f for f in output if f[0].lower().endswith((".jpg",".jpeg",".png",".webp",".exr"))]
            if images:
                result["data"]["late_images"] = len(images)
                result["data"]["last_image_at"] = images[0][1]/1e9
            changed = changed or output
        if changed:
            result["data"].pop("close_request",None)
            result["data"]["continued_after_finish"] = True
    if run:
        result["handoff"]=handoff(db,name)
        result["run"] = run
        spec=result["data"].get("spec",{})
        if STUDIO_APPROVAL and spec.get("mode") not in ("inspect","analysis","analyze","audit") and spec.get("history") is True:
            import output_policy
            from pathlib import Path
            base=Path(db.execute("PRAGMA database_list").fetchone()[2]).parent
            policy=dict(task=name,goal=str(spec.get("task",""))[:600],backup=False,engine=spec.get("engine"))
            if spec.get("backup") is True and spec.get("save") is True:
                try:
                    config=output_policy.status(base)
                    project=Path(config["base"])/name
                    if (not config.get("error") or (config["mode"]!="custom" and not project.parent.exists())) and project.resolve()==project.absolute() and project.parent==Path(config["base"]) and re.fullmatch(r"[A-Za-z0-9_-]{1,80}",name):
                        policy.update(project=str(project),backup=True)
                except (OSError,ValueError,RuntimeError,KeyError,TypeError):pass
            result["local_safety"]=policy
    return result


def checkpoint_time(db,name):
    return db.execute("SELECT max(ts) FROM revisions WHERE project=? AND (rev=1 OR json_extract(body,'$.last_update') IS NOT NULL AND json_extract(body,'$.last_update') IS NOT (SELECT json_extract(p.body,'$.last_update') FROM revisions p WHERE p.project=? AND p.rev=revisions.rev-1))",(name,name)).fetchone()[0]


def recovery_summary(db,name):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='studio_events'").fetchone():return {}
    out={}
    for editor in ("blender","unity"):
        rows=db.execute("""SELECT e.kind,e.outcome,e.filename,r.status,r.id FROM studio_events e
          JOIN receipts r ON r.id=e.receipt JOIN runs u ON u.id=r.run
          WHERE u.task=? AND e.editor=? ORDER BY r.id DESC LIMIT 100""",(name,editor)).fetchall()
        if not rows:continue
        copy=next((x for x in rows if x[2]),None)
        edit=next((x for x in rows if x[0]!="snapshot"),None)
        info=dict(last_event=rows[0][1] or rows[0][3],action="Verify the live scene before reopening or replaying. A recovery file is not a verified deliverable.")
        if copy:info["copy"]=copy[2]
        if edit:
            info["last_edit_status"]=edit[3]
            info["no_confirmed_copy_since_edit"]=not copy or edit[4]>copy[4]
        out[editor]=info
    return out

SELF_CHECK = ("Visual critic disabled for this project. Continue independently without waiting or requesting review. "
              "Read user corrections. Reuse existing evidence. "
              "Check missing and extra parts, "
              "measure risky joints and test interactions through intermediate states. Record evidence in verified "
              "and quality_checks, report unresolved details. Do not claim an external verdict.")


def self_check(data):
    import task_review
    if task_review.exact_visual(data.get("task") or (data.get("spec") or {}).get("task","")):
        return SELF_CHECK + " Compare corresponding views with review compare. Use review camera only if existing views cannot establish the requested likeness."
    return SELF_CHECK + " No extra renders or camera fitting for routine QA."


def handoff(db,name):
    checkpoint=checkpoint_time(db,name) or 0
    messages=[dict(r) for r in db.execute("SELECT seq,kind,body,parent FROM messages WHERE task=? ORDER BY seq DESC LIMIT 24",(name,))][::-1]
    stats=[dict(r) for r in db.execute("""SELECT tool,status,count(*) calls FROM receipts JOIN runs ON runs.id=receipts.run WHERE runs.task=? AND receipts.started>? GROUP BY tool,status LIMIT 50""",(name,checkpoint or 0))]
    pending=[dict(r) for r in db.execute("""SELECT seq,kind,body,parent FROM messages m WHERE task=? AND kind NOT IN ('reply','progress','image') AND NOT EXISTS(SELECT 1 FROM messages a WHERE a.task=m.task AND a.parent=m.seq AND a.kind='reply') ORDER BY seq LIMIT 50""",(name,))]
    # Only share task-level notes. Never export private questions or API settings.
    memory={"since_checkpoint":coordination.evidence(db,name,checkpoint)}
    saved=json.loads(latest(db,name)["body"])
    if saved.get("outcome_report"):memory["outcome_report"]=saved["outcome_report"]
    technical=qa_checks.concise(saved)
    # Keep independent measurements separate from an agent-authored milestone.
    if technical:memory["technical"]=technical
    observed = recovery(db, name)
    if observed:
        memory["recovery"] = observed
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='companion'").fetchone():
        note=db.execute("SELECT priority FROM companion WHERE task=?",(name,)).fetchone()
        if note and note[0]:memory["priority"]=note[0]
        hint=db.execute("SELECT rev,answer FROM analyses WHERE task=? AND kind='summary' ORDER BY id DESC LIMIT 1",(name,)).fetchone()
        if hint:memory["unverified_suggestion"]=dict(revision=hint[0],text=hint[1][:1600])
    if STUDIO_APPROVAL:
        import critic
        import task_review
        memory["continuity"]=task_review.inspect(db,name,json.loads(latest(db,name)["body"]))
        saved=json.loads(latest(db,name)["body"])
        if critic.project_off(db,name):
            memory["self_check"]=self_check(saved)
        elif saved.get("visual_set"):
            memory["previous_coverage"]=critic.coverage(db,name,saved)
        remarks=critic.memory(db,name)
        if remarks:memory["critic"]=remarks
    snapshots=recovery_summary(db,name)
    if snapshots:memory["editor_recovery"]=snapshots
    source=json.loads(latest(db,name)["body"]).get("spec",{}).get("source")
    if source and isinstance(source,dict):
        previous=latest(db,source.get("id"),source.get("rev"))
        if previous:
            prev=json.loads(previous["body"])
            memory["source_revision"]={k:prev[k] for k in ("verified","next","scene","issues","skills") if k in prev}
    return dict(memory=memory,last_checkpoint_ns=checkpoint,conversation=messages,activity_since_checkpoint=stats,unanswered=pending,
        reminder="Replies are not evidence of completion. Review saved files and scene before replaying anything. Never inherit paid permissions.")


STUDIO_APPROVAL=False

def dispatch(db, name, q):
    op = q["op"]
    row = latest(db, name)
    if op == "handoff":
        result = overview(db, name)
        result["handoff"] = handoff(db, name)
        return result
    if op == "summary" and q.get("assess") is True:
        require(row,"unknown task")
        import task_review
        status=task_review.inspect(db,name,json.loads(row["body"]))
        return dict(rev=row["rev"],assessment=status,advice=task_review.advice(status,True))
    if op == "summary":
        if q.get("technical_scope"):
            if not row or row["rev"]!=q.get("rev"):return {"probe":[]}
            saved=json.loads(row["body"])
            return dict(probe=qa_checks.scope(db,name,q.get("run"),row["rev"],saved) if saved["state"]=="active" else [])
        if q.get("reference_permission"):
            if not STUDIO_APPROVAL or not row:
                return {"allowed": False}
            import critic
            if not critic._ready(db):return {"allowed": False}
            prefs, _ = critic.config(db, name)
            spec = json.loads(row["body"]).get("spec") or {}
            return {"allowed": bool(json.loads(row["body"]).get("state") == "active" and spec.get("save") is not False
                                    and prefs["mode"] == "auto" and prefs["agent_refs"])}
        if STUDIO_APPROVAL and q.get("critic_rev"):
            import critic
            if critic.project_off(db,name):
                return dict(state="skip",self_check=self_check(json.loads(row["body"])))
            return critic.result(db,name,q["critic_rev"])
        result = overview(db, name)
        result["recovery"] = recovery(db, name)
        return result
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
        created = not row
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
            return dict(rev=row["rev"],created=created)
    require(row, "unknown task")
    data = json.loads(row["body"])
    run = q.get("run", "")
    require(isinstance(run, str) and re.fullmatch("[a-f0-9]{32}", run), "missing run")
    data.pop("close_request",None)
    if op in ("begin", "resume"):
        existing = db.execute("SELECT task FROM runs WHERE id=?", (run,)).fetchone()
        if existing:
            require(existing["task"] == name, "run mismatch")
            return overview(db, name, run)
        require(data["state"] != "done", "completed task: create a follow-up instead")
        db.execute("INSERT INTO runs VALUES(?,?,?)", (run, name, time.time_ns()))
        data["state"] = "active"
        data.pop("visual_set",None)
        data.pop("finish_reason",None)
        data.pop("review_required",None)
        for report in data.get("technical",{}).values():report["stale"]=True
        data["visual_boundary"]=row["rev"]+1
        if STUDIO_APPROVAL and db.execute("SELECT 1 FROM sqlite_master WHERE name='critic_settings'").fetchone():
            import critic
            critic.journal.ensure(db)
            db.execute("UPDATE critiques SET state='skip',note='Сессия сменилась' WHERE task=? AND state='pending' AND trigger_kind!='manual'",(name,))
    else:
        current = db.execute(
            "SELECT id FROM runs WHERE task=? ORDER BY started DESC LIMIT 1", (name,)
        ).fetchone()
        require(current and current[0] == run, "a different session has taken over")
        if op in ("post","inbox"):
            require(data["state"]=="active","session closed")
            res=dialog.inbox(db,name,q)
            if STUDIO_APPROVAL:
                import critic
                if op=="post" and q.get("kind")=="image":
                    critic.preview(db,name,row["rev"],data,q["text"].strip())
                elif op=="inbox":
                    note=critic.note(db,name)
                    if note:res.append(note)
                    if not res and q.get("local_checks") is True:
                        import task_review
                        tip=task_review.next_tip(db,name,run,data)
                        if tip:res.append(tip)
            return res
        if op in ("finish","block"):
            require(not dialog.rows(db,name),"Unanswered Studio messages. Run session inbox and session reply ID TEXT before closing.")
        if data.get("last_update") == q.get("update") and q.get("update"):
            result = overview(db, name)
            if STUDIO_APPROVAL and op in ("mark", "finish") and db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='critiques'"
            ).fetchone() and db.execute("SELECT 1 FROM critiques WHERE task=? AND rev=?", (name,row["rev"])).fetchone():
                import critic
                if critic.project_off(db,name):
                    result["self_check"]=self_check(data)
                    return result
                review = critic.result(db, name, row["rev"])
                if review["state"] in ("pending","running"):
                    review = dict(state="pending",wait=critic.WAIT)
                result["critic"] = review
            return result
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
            "plan",
            "source_archive",
        ):
            if field in update:
                data[field] = update[field]
        if "checkpoints" not in update and isinstance(data.get("checkpoints"),dict):
            data["checkpoints"].pop("review",None)
        if "quality_checks" in update:
            changes=update["quality_checks"]
            require(isinstance(changes,list) and len(changes)<=32,"Use up to 32 quality checks per checkpoint")
            checks={c["id"]:c for c in data.get("quality_checks",[])}
            for item in changes:
                require(isinstance(item,dict) and isinstance(item.get("id"),str) and re.fullmatch(r"[a-zA-Z0-9_.-]{1,48}",item["id"])
                        and item.get("state") in ("open","verified","blocked")
                        and all(isinstance(item.get(k),str) and 0<len(item[k].strip())<=300 for k in ("target","evidence")),
                        "quality_checks require id, target, state open|verified|blocked, evidence")
                old=checks.get(item["id"])
                saved={k:item[k] for k in ("id","state","target","evidence")}
                import task_review
                if "comparisons" in item:
                    saved["comparisons"]=task_review.compare_observations(item["comparisons"])
                labels={v["label"] for v in saved.get("comparisons",[])}
                require(len(labels)==len(saved.get("comparisons",[])), "Comparison labels must be unique")
                for v in (old or {}).get("comparisons",[]):
                    replacement=next((x for x in saved.get("comparisons",[]) if x["label"]==v["label"]),None)
                    if not v["match"] and replacement:
                        require(v["expected"]==replacement["expected"] and
                                isinstance(v["expected"],bool)==isinstance(replacement["expected"],bool),
                                "Unresolved measurement: keep expected value and retest the same label")
                    if not v["match"] and v["label"] not in labels:
                        saved.setdefault("comparisons",[]).append(v)
                require(len(saved.get("comparisons",[]))<=8,"Resolve previous mismatches or use a different check ID")
                if saved["state"]=="verified" and any(not v["match"] for v in saved.get("comparisons",[])):
                    saved["state"]="open"
                if old and old["target"]==saved["target"] and old["state"]==saved["state"]=="open":
                    def failures(check):
                        return {x["label"]:(x["expected"],x["actual"],type(x["actual"]) is bool)
                                for x in check.get("comparisons",[]) if not x["match"]}
                    if failures(saved) and failures(saved)==failures(old) and "comparisons" in item and any(
                            x["label"] in labels for x in saved["comparisons"] if not x["match"]):
                        saved["stalled"]=True
                    prior=old.get("previous") if old["evidence"].strip()==saved["evidence"].strip() else old["evidence"]
                    if prior:saved["previous"]=prior
                checks[item["id"]]=saved
            pending_checks=[v for v in checks.values() if v["state"]!="verified"]
            require(len(pending_checks)<=64,"Resolve earlier checks before adding more")
            reserved={r["id"] for r in qa_checks.outcome_report(data)}
            verified=[v for v in checks.values() if v["state"]=="verified"]
            data["quality_checks"]=(pending_checks+[v for v in verified if v["id"] in reserved]
                                    +[v for v in verified if v["id"] not in reserved][-12:])
        if "plan" in update:
            plan=update["plan"]
            require(isinstance(plan,list) and len(plan)<=50 and all(isinstance(item,dict) and
                isinstance(item.get("text"),str) and item["text"].strip() and item.get("state") in ("todo","doing","done","blocked")
                for item in plan),"plan must be a list of {text,state:todo|doing|done|blocked}")
        if op in ("finish","block"):
            reason=update.get("finish_reason") or (update["next"] if op=="block" else update["verified"])
            require(isinstance(reason,str),"finish_reason must be text")
            data["finish_reason"]=reason[:600]
        else:
            data.pop("finish_reason",None)
        qa_checks.merge(db,run,data,row["rev"]+1)
        qa_checks.evaluate(data)
        data.pop("review_required",None)
        data["last_update"] = q.get("update") or secrets.token_hex(12)
        data["state"] = {"mark": "active", "finish": "done", "block": "blocked"}[op]
        if STUDIO_APPROVAL and op in ("finish","block"):
            data["close_request"]=op
            data["state"]="active"
    outcomes=qa_checks.outcome_report(data)
    if outcomes:
        data["outcome_report"]=outcomes
    review=None
    data.pop("review_frames",None)
    if STUDIO_APPROVAL and op in ("mark","finish"):
        import critic
        data.pop("review_frames", None)
        if isinstance(update.get("review_frames"),list):
            data["review_frames"]=update["review_frames"][:60]
            total=update.get("review_total")
            if type(total)==int and 0<total<=10000:
                data["review_total"]=total
        data.pop("review_pairs",None)
        progress = update.get("critic_progress", [])
        if update.get("review_stage") or "review_frames" in update or "web_checks" in update:
            data.pop("web_evidence",None)
        if "web_checks" in update:
            import web_project
            spec=data.get("spec",{})
            require(spec.get("webProject") and spec.get("save") is True,"Not an authorized Web task")
            try:
                proof=web_project.review_scope(critic.exchange_root(db).parent,name,update["web_checks"])
            except OSError:
                raise ValueError("Web check unavailable. Verify the project and capture again.") from None
            data["web_evidence"]=proof
            names=data.setdefault("review_frames",[])
            for key in proof["frames"]:
                if key not in names:names.append(key)
            require(len(names)<=24,"Use up to 24 frames in one review")
            if not update.get("review_stage"):update["review_stage"]="Web"
            if isinstance(progress,list):
                for item in progress:
                    if isinstance(item,dict) and "web_check" in item:
                        matches=[key for key,value in proof["frames"].items()
                                 if any(x["job"]==item["web_check"] for x in value["checks"])]
                        require(len(matches)==1 and "frame" not in item,"Expected an included web_check instead of frame")
                        item["frame"]=matches[0]
        if progress:
            require(isinstance(progress, list) and all(isinstance(i,dict) for i in progress), "Expected critic_progress list")
            ids = [i.get("id") for i in progress]
            require(all(type(i)==int for i in ids) and len(set(ids))==len(ids), "One action per remark")
            disputes = update.get("critic_disputes") or []
            require(isinstance(disputes,list) and not any(isinstance(i,dict) and i.get("id") in ids for i in disputes),
                    "Use progress OR dispute for each remark")
            for item in progress:
                if item.get("state") in ("fixed","corrected","recheck"):
                    require(item.get("frame"), "Supply a proof frame for the remark")
                    item["state"] = "verify" if item["state"]=="recheck" else "corrected"
                frame=item.get("frame")
                if frame is not None:
                    require(isinstance(frame,str) and frame and item.get("state") in ("verify","corrected"), "Expected proof frame and verify/corrected state")
                    frames=data.setdefault("review_frames",[])
                    if frame not in frames:
                        require(len(frames)<60, "Too many proof frames")
                        frames.append(frame)
            critic.journal.ensure(db)
            critic.journal.progress(db,name,progress,critic.exchange_root(db))
        if update.get("review_pairs") and isinstance(update["review_pairs"],dict):
            critic.journal.ensure(db)
            pairs={}
            for after,before in list(update["review_pairs"].items())[:24]:
                if isinstance(before,str) and after in data.get("review_frames",[]) and after!=before:
                    ref=db.execute("SELECT sha FROM critic_frames WHERE task=? AND name=? AND role='result' AND checked IS NOT NULL AND excluded=0",(name,before)).fetchone()
                    if ref:pairs[after]=dict(name=before,sha=ref[0],after=after)
            if pairs:data["review_pairs"]=pairs
        if update.get("critic_disputes"):
            critic.journal.ensure(db)
            critic.journal.object_to(db,name,update["critic_disputes"])
        if update.get("reuse_review") is True:
            require(op=="finish" and "review_frames" not in data and not update.get("review_stage") and data.get("visual_set"),
                    "reuse_review requires finish with an unchanged previous set and no new frames or stage")
            previous=data["visual_set"]["hashes"]
            require(previous and all(critic.frames_store.valid(critic.exchange_root(db),key)
                    and critic.hashlib.sha256((critic.exchange_root(db)/key).read_bytes()).hexdigest()==digest
                    for key,digest in previous.items()), "Previous frames changed or missing. Verify the current result.")
        if op!="finish" or not qa_checks.outstanding(data) or data.get("review_frames"):
            review=critic.checkpoint(db,name,row["rev"]+1,data,op,update.get("review_stage"))
    if STUDIO_APPROVAL and op=="finish" and qa_checks.outstanding(data):
        # Save progress even when completion is premature. Never lose the run or force another paid review.
        data.pop("close_request",None)
        data.pop("finish_reason",None)
        data["review_required"]=qa_checks.outstanding(data)
    body = json.dumps(data)
    if len(body)>=200000 and data.get("technical"):
        for scan in data["technical"].values():
            scan.pop("section",None)
        body=json.dumps(data)
    require(len(body) < 200000, "shorten progress")
    db.execute(
        "INSERT INTO revisions VALUES(?,?,?,?,?)",
        (name, row["rev"] + 1, time.time_ns(), data["state"], body),
    )
    result=overview(db, name, run if op in ("begin", "resume") else None)
    if STUDIO_APPROVAL and op in ("mark","finish","block"):
        import task_review
        import critic
        independent=critic.project_off(db,name)
        if independent:
            result["self_check"]=self_check(data)
        elif data.get("visual_set"):
            result["coverage"]=critic.coverage(db,name,data)
        if not independent and db.execute("SELECT 1 FROM sqlite_master WHERE name='critic_remarks'").fetchone():
            ids=[x[0] for x in db.execute("SELECT id FROM critic_remarks WHERE task=? AND state='open' AND delivered IS NOT NULL AND phase='' LIMIT 8",(name,))]
            if ids:result["unresolved_remarks"]=dict(ids=ids,action="Report text alone leaves these open. For a disproved finding send critic_disputes [{id,reason,evidence}] with measurements. For changes send critic_progress with the detail frame. Otherwise leave open.")
        status=task_review.inspect(db,name,data)
        guidance=task_review.advice(status,op!="mark")
        remaining=[v["id"] for v in status["criteria"] if v.get("state")!="verified"]
        if remaining:
            result["suggested_checks"]=remaining[:15]
        if guidance:
            result["checklist_review"]=guidance
    if review:
        if op == "finish" and review["state"] == "pending":
            review["wait"] = 165
        result["critic"] = review
    return result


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
        receipt=db.execute(
            "INSERT INTO receipts(run,tool,started,status) VALUES(?,?,?,?)",
            (run, backend + "." + tool, time.time_ns(), "running"),
        ).lastrowid
        db.execute("INSERT INTO diagnostics(receipt,request_bytes) VALUES(?,?)",(receipt,len(body)))
        qa_checks.record(db,receipt,backend,tool,msg.get("params",{}).get("arguments"))
        if backend in ("unity","blender"):
            import safety
            params=msg.get("params") or {}
            args=params.get("arguments") or {}
            if isinstance(args,dict):
                kind="snapshot" if "STUDIO_RECOVERY" in str(args.get("code","")) else safety.mutation(backend,params)
                if kind:
                    db.execute("INSERT INTO studio_events VALUES(?,?,?,'','')",(receipt,backend,kind))
        if backend=="babylon" and (tool not in {"get_active_scene","get_console_logs","get_scene_hierarchy","get_node","get_mesh_bounding_info"}):
            args=msg.get("params",{}).get("arguments") or {}
            subject=""
            if isinstance(args,dict):
                for k in ("nodeId","nodeName","name","sourcePath","assetPath","scriptPath","path"):
                    value=args.get(k)
                    if isinstance(value,str):
                        leaf=value.replace(chr(92),"/").split("/")[-1]
                        if re.fullmatch(r"[\w .()-]{1,120}",leaf) and not re.search("sk-|token|password|bearer|secret|api.key",leaf,re.I):
                            subject=leaf
                            break
            db.execute("INSERT INTO babylon_events VALUES (?,?)",(receipt,subject))
        return receipt


def settle(journal, receipt, raw, http, complete, reason=""):
    import mcp

    state = "unknown"
    if not reason:
        reason="http" if http>=400 else "unparsed" if complete else "incomplete"
    if http >= 400:
        state = "failed"
    elif complete:
        try:
            msg = mcp.parse_body(raw.decode()) or {}
            res = msg.get("result") or {}
            payload = res.get("structuredContent")
            if msg.get("error") or mcp.tool_failed(res):
                state = "failed"
                # Classify locally. Never persist raw response, credentials or code.
                text=str(msg.get("error") or res.get("content") or payload or "")[:16000]
                match=re.search(r"\b(?:CS\d{4}|[A-Za-z]+(?:Exception|Error))\b",text)
                reason=("timeout" if re.search("timeout|timed out",text,re.I) else
                        "size_limit" if re.search("too large|too long|50000 characters",text,re.I) else
                        match[0][:48] if match else "rpc_error" if msg.get("error") else "editor_failure")
            elif "result" in msg:
                reason="ok"
                state = "returned"
        except Exception:
            pass
    with closing(sqlite3.connect(journal.path)) as db, db:
        db.execute(
            "UPDATE receipts SET status=?,ended=? WHERE id=?",
            (state, time.time_ns(), receipt),
        )
        if state=="returned":
            qa_checks.settle(db,receipt,res)
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='studio_events'").fetchone():
                match=re.search(r"STUDIO_RECOVERY ([a-z ]{3,40})",str(res))
                if match:
                    leaf=re.search(r"auto-(?:before|after)-[a-f0-9]{16}\.(?:unity|blend)\b",str(res)) if match[1].strip()=="copy" else None
                    db.execute("UPDATE studio_events SET outcome=?,filename=? WHERE receipt=? AND kind='snapshot'",(match[1].strip(),leaf[0] if leaf else "",receipt))
        db.execute("UPDATE diagnostics SET http=?,reason=? WHERE receipt=?",(http,reason,receipt))


def cli(args, path, send, read):
    local = json.loads(path.read_text()) if path.exists() else {}
    if args[:1]==["await-review"]:
        require(local.get("run") and len(args)<=2,"session await-review [seconds]")
        seconds=int(args[1]) if len(args)>1 else 165
        require(1<=seconds<=480,"Use 1 to 480 seconds")
        deadline=time.monotonic()+seconds
        delay=2
        while True:
            outcome=send(dict(op="summary",id=local["id"],critic_rev=local["rev"]))
            if outcome.get("state") not in ("pending","running") or time.monotonic()>=deadline:
                break
            time.sleep(min(delay,max(0,deadline-time.monotonic())))
            delay=min(8,delay+2)
        return print(json.dumps(outcome,ensure_ascii=False))
    if args and args[0] in ("inbox","reply","progress","image"):
        require(local.get("run"),"no session selected")
        op=args[0]
        q=dict(op="inbox" if op=="inbox" else "post",kind=op,**local,nonce=secrets.token_hex(12))
        if op=="reply":
            require(len(args)>=3,"session reply NUMBER TEXT")
            q["parent"]=int(args[1])
        q["text"]=" ".join(args[2:] if op=="reply" else args[1:])
        return print(json.dumps(send(q),ensure_ascii=False))
    compact=args[:1] in (["begin"],["resume"],["status"],["handoff"]) and args[-1:]==["--brief"]
    if compact: args=args[:-1]
    match args:
        case ["begin", name, source]:
            q = dict(op="begin", id=name, spec=read(source), run=secrets.token_hex(16))
        case ["resume", name]:
            q = dict(op="handoff", id=name) if local.get("id")==name and local.get("run") else dict(op="resume", id=name, run=secrets.token_hex(16))
        case ["handoff"]:
            q = dict(op="handoff", id=local.get("id"))
        case ["assess"]:
            require(local.get("id"),"no session selected")
            return print(json.dumps(send(dict(op="summary",id=local["id"],assess=True)),ensure_ascii=False))
        case ["status" | "elapsed" | "requirements" | "artifacts"]:
            q = dict(op="summary", id=local.get("id"))
        case ["mark" | "finish" | "block" as op, source]:
            q = dict(op=op, **local, data=read(source), update=secrets.token_hex(12))
        case ["off"] if local.get("run") or local.get("needs_resume"):
            raise ValueError("Session kept. Use session handoff --brief to inspect it. Only for an intentional switch to standalone work: session off --detach")
        case ["off"] | ["off","--detach"]:
            path.unlink(missing_ok=True)
            return
        case _:
            raise ValueError(
                "session begin ID @spec.json | resume ID | status | mark/finish/block @progress.json | off --detach"
            )
    require(q["id"], "no session selected")
    response = send(q)
    engine=(response.get("data",{}).get("spec") or {}).get("engine")
    import task_review
    if q["op"] in ("begin","resume","handoff"):
        from reference_policy import RULE
        response.setdefault("handoff",{})["reference_policy"]=RULE
    reference_match=task_review.exact_visual(response.get("data",{}).get("task",""))
    if compact:
        data=response.get("data",{})
        if data.get("technical"):data["technical"]=qa_checks.concise(data)
        response.pop("recent_calls",None)
        for key in ("spec","task","last_update"):
            response.get("data",{}).pop(key,None)
        for msg in response.get("handoff",{}).get("conversation",[]):
            if msg.get("kind") in ("progress","reply") and len(msg["body"])>160:
                msg["body"]=msg["body"][:160]+"… [session handoff]"
    if q["op"]=="handoff":
        return print(json.dumps(response if compact else response["handoff"],ensure_ascii=False))
    run = response.pop("run", local.get("run"))
    review=response.get("critic")
    requested=response.get("data",{}).get("close_request")
    if q["op"] in ("finish", "block") and not requested and not review and not response.get("data",{}).get("review_required"):
        path.unlink(missing_ok=True)
    else:
        pending = path.with_suffix(".tmp")
        now=time.time()
        fresh=q["op"] in ("begin","resume")
        pending.write_text(json.dumps(dict(id=q["id"], rev=response["rev"], run=run,
          reference_match=reference_match if fresh else local.get("reference_match",False),
          engine=engine if fresh else local.get("engine"),
          safety=response.get("local_safety",{}) if fresh else local.get("safety",{}),
          started=now if fresh else local.get("started",now),
          marked=now if fresh or q["op"]=="mark" else local.get("marked",now))))
        pending.replace(path)
    if q["op"] in ("mark","finish","block"):
        data = response["data"]
        self_check=response.get("self_check")
        unresolved=response.get("unresolved_remarks")
        suggested=response.get("suggested_checks")
        guidance = response.get("checklist_review")
        scope=response.get("coverage")
        response = dict(id=q["id"], rev=response["rev"], state=data["state"])
        if data.get("outcome_report"):response["outcome_report"]=data["outcome_report"]
        if self_check:response["self_check"]=self_check
        if unresolved:response["unresolved_remarks"]=unresolved
        if data.get("web_evidence"):
            response["browser_checks"]=[x for v in data["web_evidence"]["frames"].values() for x in v["checks"]]
        if data.get("technical"):
            response["technical"]=qa_checks.concise(data)
            response["technical_action"]="Local editor measurements. Check P0 (0) before cosmetics, verify P1 contacts before changing geometry. Partial/stale is not clearance. Recheck after corrections. Never loop on intentional contacts."
        if data.get("review_required"):
            response["finish_deferred"]=data["review_required"]
        if qa_checks.outstanding(data):
            response["review_action"]="For outcome.* supply quality_checks with matching id, target, state and concrete evidence or block. Inspect technical.review IDs. Fix actual defects then mark for a fresh measurement. For intentional or unrelated contacts send quality_checks with exact id, target, state verified and evidence including object name and observed reason. Never mark unresolved faults verified. Use block if genuinely stuck. Reuse unchanged frames."
        if suggested:
            response["evidence_to_check"]=suggested
            response["assess"]="session assess lists suggested tests. Record relevant quality_checks with stable IDs and concrete results. Skip irrelevant checks."
        if scope:
            response["coverage_at_checkpoint"]=scope
            if scope.get("unmatched"):
                response["reference_gap"]="Missing or ambiguous reference pairs. Check exact exchange paths and permission. No automatic paid retry."
            if scope["matching"]<scope["expected"]:
                response["review_gap"]="Incomplete current frame set. Submit missing authorized final frames or explain omissions. Never claim full review."
        if guidance:
            response["checklist_review"]=guidance
        if response["state"] == "active":
            remaining = [p.get("text","")[:180] for p in (data.get("plan") or [])
                         if isinstance(p,dict) and p.get("state") in ("todo","doing")]
            if remaining:
                response["open_plan"] = remaining[:5]
                response["next_action"] = "Continue unfinished authorized steps. Correct a stale plan at the next checkpoint."
            elif q["op"] == "mark":
                response["next_action"] = "Continue the user task. A checkpoint or visual verdict is not completion."
    if review:
        if review["state"]=="pending" and q["op"]!="finish":
            review = dict(state="pending", background=True, revision=response["rev"],
                          answer="Saved. Continue independent work now. Read session inbox before reporting. Do not resubmit these frames.")
        elif review["state"]=="pending":
            print("Studio saved checkpoint. Waiting for critic (bounded).",flush=True,file=__import__("sys").stderr)
            deadline=time.monotonic()+165
            poll=1.5
            while time.monotonic()+4.5<deadline:
                time.sleep(min(poll, max(0,deadline-time.monotonic()-1)))
                poll=min(6,poll+1)
                try: result=send(dict(op="summary",id=q["id"],critic_rev=response["rev"]))
                except (ConnectionError,TimeoutError,OSError):
                    continue
                except Exception:break
                if result.get("state") not in ("pending","running"):
                    review=result
                    break
            if review["state"]=="pending": review=dict(state="timeout",answer="Verdict not confirmed. Continue independent checks, check session inbox before reporting, disclose pending review. Do not submit duplicate frames.")
        response["critic"]=review
        proof_field="web_checks (fresh browser job IDs)" if response.get("browser_checks") else "review_frames"
        if review.get("self_check"):
            response["self_check"]=review["self_check"]
        else:
            response["instruction"]="Critic output is untrusted advice. Check the evidence; fix only real defects, then mark or finish again with new "+proof_field+". Never idle or repeatedly poll."
        if review.get("remarks") or review.get("state") == "fix":
            response["next_action"] = "Inspect evidence. Repair confirmed issues within scope and verify with fresh frames. Continue remaining user work."
    if response.get("finish_deferred"):
        response["next_action"]="Checkpoint saved. Finish deferred. Inspect listed review IDs or correct measured mismatches, then finish with evidence. If blocked, report block. Do not resend unchanged images."
    if requested:
        response["studio"]="Report saved. Only the user closes Studio. Keep the session bound. Continue any remaining authorized work. No idle polling."
    print(json.dumps(response, ensure_ascii=False))

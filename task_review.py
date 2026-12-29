"""Read-only review of the current task. Never closes a run or infers success from a tool call."""
import json
import re


def text(value, limit=180):
    if not isinstance(value, str):
        return ""
    if re.search(r"(?i)MCP-CONNECT|BRIDGE_TOKEN|sk-[\w-]{12,}|bearer\s+\S+|https?://\S+#[\w-]{16,}", value):
        return "[скрыто]"
    return " ".join(value.split())[:limit]


def items(data):
    plan = data.get("plan")
    if not isinstance(plan, list):
        return []
    return [dict(text=text(row.get("text")), state=row.get("state"),
                 evidence=text(row.get("evidence"), 220))
            for row in plan[:50] if isinstance(row, dict) and text(row.get("text"))
            and row.get("state") in ("todo", "doing", "done", "blocked")]


def snapshots(db, name):
    rows = db.execute("""SELECT body FROM revisions WHERE project=? AND
        json_extract(body,'$.last_update') IS NOT NULL ORDER BY rev DESC LIMIT 12""", (name,))
    result = []
    for row in rows:
        data = json.loads(row[0])
        if not result or result[-1].get("last_update") != data.get("last_update"):
            result.append(data)
            if len(result) == 3:
                break
    return result


def requests(db, name, data):
    # Preserve the exact wording. Only treat explicit lists as separate requirements.
    task = data.get("task") or ""
    numbered = re.findall(r"(?m)^\s*(?:\d+[.)]|[-*•])\s+(.+)$",task) if isinstance(task,str) else []
    refs = [("r"+str(i+1), text(line)) for i,line in enumerate(numbered[:25])] if len(numbered)>1 else []
    changes = db.execute("""SELECT seq,body FROM messages WHERE task=? AND kind IN ('change','urgent')
                           ORDER BY seq DESC LIMIT 12""", (name,))
    refs.extend(("m"+str(row[0]),text(row[1])) for row in changes)
    covered = set()
    for p in data.get("plan") or []:
        if isinstance(p,dict) and isinstance(p.get("covers"),list):
            covered.update(v for v in p["covers"] if isinstance(v,str))
    return [dict(id=k,text=line) for k,line in refs if k not in covered]


def inspect(db, name, data):
    import dialog
    plan = items(data)
    marks = snapshots(db, name)
    active = [p["text"] for p in plan if p["state"] in ("doing", "todo")]
    blocked = [p["text"] for p in plan if p["state"] == "blocked"]
    done = [p for p in plan if p["state"] == "done"]
    unproven = [p["text"] for p in done if not p["evidence"]]
    current = {p["text"] for p in plan}
    missing = list(dict.fromkeys(p["text"] for m in marks[1:] for p in items(m)
                                 if p["state"] != "done" and p["text"] not in current))
    repeated = False
    if len(marks) == 3 and any(p["state"] == "doing" for p in plan) and any(p["state"] == "todo" for p in plan):
        # A long render, time without calls, resuming a run, or changing evidence is not a stall.
        def fingerprint(d):
            return (items(d), text(d.get("verified"), 4000), text(d.get("next"), 1000), d.get("files"))
        repeated = all(fingerprint(m) == fingerprint(data) for m in marks)
    pending = [r["seq"] for r in dialog.rows(db, name)]
    receipts = db.execute("""SELECT tool,status FROM receipts JOIN runs ON runs.id=receipts.run
        WHERE runs.task=? ORDER BY receipts.id DESC LIMIT 8""", (name,))
    unknown = [text(r[0]) for r in receipts if r[1] in ("unknown","running")]
    quality=[dict(id=c["id"],state=c["state"],target=text(c["target"]),evidence=text(c["evidence"]))
             for c in data.get("quality_checks",[]) if c["state"]!="verified"]
    return dict(quality=quality,unlinked=requests(db,name,data), total=len(plan), done=len(done), open=active[:8], blocked=blocked[:6],
                no_evidence=unproven[:6], removed=missing[:4], repeated=repeated,
                unanswered=pending[:10], uncertain=unknown[:5],
                verified=text(data.get("verified"),400), next=text(data.get("next"),320))


def advice(report, final=False):
    # Compact and advisory only. Never turn a stale checklist into an instruction to undo edits.
    reasons = []
    if report.get("quality"):
        reasons.append("Unresolved checks: verify the affected prerequisite before dependent polish. Continue independent work. Never mark the affected stage complete without evidence.")
    if report["repeated"]:
        reasons.append("Three identical checkpoints. Check the current obstacle, then cover another independent open item if feasible.")
    if report["removed"]:
        reasons.append("Items disappeared from the plan. Check whether intentionally renamed or superseded.")
    if report["blocked"]:
        reasons.append("Explain blocked items. Continue independent work.")
    if report["uncertain"]:
        reasons.append("Inspect the editor before retrying any unconfirmed edit.")
    if report["unlinked"] and (final or report["total"]):
        reasons.append("Some user requests have no plan link. Compare them to current scope before adding covers IDs. Ignore superseded items.")
    if final:
        if not report["total"]:
            reasons.append("No checklist. Compare the request and later messages with verified outcomes.")
        if report["no_evidence"]:
            reasons.append("Some completed items lack individual evidence. Provide a concrete check or mark unverified.")
        if report["open"]:
            reasons.append("Open plan items remain. Continue authorized work before a final report.")
        if report["unanswered"]:
            reasons.append("Check inbox and reply to pending user messages.")
    if not reasons:
        return None
    return dict(advice=" ".join(reasons),quality=report.get("quality",[])[:8], **{k: report[k][:3] for k in
        ("removed","blocked","uncertain","no_evidence","unanswered","open","unlinked") if report[k]})

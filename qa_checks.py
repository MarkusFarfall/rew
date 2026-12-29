"""Bounded, local technical evidence. Receipts, not agent progress text, supply scans."""
import json
import re
import math
import qa_probes

SCHEMA = """
CREATE TABLE IF NOT EXISTS technical_receipts(
 receipt INTEGER PRIMARY KEY, editor TEXT NOT NULL, report TEXT);
"""
TOOLS={"blender":"blender.execute_blender_code","unity":"unity.execute_code"}
CODE={"blender":qa_probes.BLENDER,"unity":qa_probes.UNITY}

def record(db,receipt,editor,tool,args):
    if editor in CODE and editor+"."+tool==TOOLS[editor] and isinstance(args,dict):
        program=args.get("code")
        if isinstance(program,str) and program.replace("\r\n","\n").strip()==CODE[editor].strip():
            db.execute("INSERT INTO technical_receipts VALUES (?,?,NULL)",(receipt,editor))

def clean(s):
    if not isinstance(s,str) or re.search(r'(?i)https?://|sk[-_]|token|secret|password|bearer|api.key|MCP-CONNECT|[/\\]',s):
        return "…"
    return re.sub(r'[^\w .+()\-]','_',s)[:90]

def parse(response):
    def walk(obj,d=0):
        if d>6:return
        if isinstance(obj,dict):
            for key in ("structuredContent","result","content","text","data"):
                if key in obj:yield from walk(obj[key],d+1)
        elif isinstance(obj,list):
            for it in obj[:8]:yield from walk(it,d+1)
        elif isinstance(obj,str):
            if obj.lstrip().startswith("{"):
                try:yield from walk(json.loads(obj),d+1)
                except ValueError:pass
            for line in obj.splitlines():
                if "STUDIO_QA {" in line:
                    try:yield json.loads(line.partition("STUDIO_QA ")[2])
                    except ValueError:continue
    raw=next(walk(response))
    def number(n):
        if type(n)!=int or not 0<=n<=10**8:raise ValueError()
        return n
    out={k:number(raw[k]) for k in ("objects","checked","ms","total")}
    out.update(scene=clean(raw["scene"]),mode=clean(raw.get("mode","")),partial=[clean(v) for v in raw["partial"][:12]],findings=[])
    for pr,kind,a,b,n in raw['findings'][:36]:
        if number(pr)>3:raise ValueError()
        out["findings"].append([pr,clean(kind),clean(a),clean(b),number(n)])
    if re.fullmatch("[a-f0-9]{64}",str(raw.get("inventory",""))):
        out.update(inventory=raw["inventory"],high_complete=raw.get("high_complete") is True)
    if raw.get("section"):
        s=raw["section"][0]
        if s["axis"] not in ("X","Y","Z") or not math.isfinite(s["at"]):raise ValueError()
        view=dict(axis=s["axis"],at=s["at"],objects=[clean(x) for x in s["objects"][:2]])
        for k in ("a","b"):
            view[k]=[l for l in s[k][:120] if len(l)==4 and all(type(v)==int and abs(v)<=20000 for v in l)]
        out["section"]=view
    return out

def settle(db,receipt,response):
    if not db.execute("SELECT 1 FROM technical_receipts WHERE receipt=?",(receipt,)).fetchone():return
    try:result=parse(response)
    except (ValueError,TypeError,IndexError,KeyError,StopIteration,OverflowError):return
    db.execute("UPDATE technical_receipts SET report=? WHERE receipt=?",(json.dumps(result),receipt))

def timeline(db,run,editor):
    row=db.execute("""SELECT r.id,r.status,t.report,t.editor FROM receipts r
        LEFT JOIN technical_receipts t ON t.receipt=r.id WHERE r.run=? AND
        (r.tool=? OR (?='unity' AND (r.tool LIKE 'unity.manage_%' OR r.tool='unity.execute_menu_item')))
        ORDER BY r.id DESC LIMIT 1""",(run,TOOLS[editor],editor)).fetchone()
    return row

def scope(db,name,run,rev,data):
    if not db.execute("SELECT 1 FROM runs WHERE task=? AND id=? AND started=(SELECT MAX(started) FROM runs WHERE task=?)",(name,run,name)).fetchone():
        return []
    engine=data.get("spec",{}).get("engine")
    enabled=[]
    for editor in CODE:
        if engine in ("unity","blender","babylon") and editor!=engine:continue
        row=timeline(db,run,editor)
        if row and row[1]=="returned" and (not row[3] or not row[2]):enabled.append(editor)
    return enabled

def automatic(local,send,workspace,backend,failed):
    # Don't probe an unbound backend or switch projects. No file writes or Play transitions.
    try:
        info=send(dict(op="summary",id=local["id"],run=local["run"],rev=local["rev"],technical_scope=True))
    except Exception:return ["scope"]
    problems=[]
    if not isinstance(info,dict) or not isinstance(info.get("probe"),list):return []
    for editor in info.get("probe",[]):
        if editor not in CODE or backend and backend!=editor:continue
        try:
            client=workspace.client(editor)
            client.run_id=local["run"]
            client.rpc_timeout=16
            res=workspace.blender_code(CODE[editor]) if editor=="blender" else workspace.call(TOOLS[editor],dict(action="execute",code=CODE[editor]))
            if failed(res):problems.append(editor)
        except Exception:
            problems.append(editor)
    return problems

def merge(db,run,data,rev):
    reports=dict(data.get("technical",{}))
    for editor in CODE:
        row=timeline(db,run,editor)
        old=reports.get(editor)
        if not row and not old:continue
        if not row or row[1]!="returned" or not row[2]:
            reports[editor]=dict(old or {},stale=True)
            continue
        if old and old.get("receipt")==row[0]:continue
        r=json.loads(row[2])
        r.update(receipt=row[0],revision=rev)
        if old and old.get("receipt"):
            same=old.get("scene")==r["scene"] and old.get("mode")==r["mode"]
            if same:
                r["previous"]=dict(total=old["total"],revision=old["revision"],partial=bool(old.get("partial")))
            # Missing or truncated evidence must not silently clear severe unresolved flags.
            prior=old.get("pending",[])+[item for item in old["findings"] if item[0]==0]
            # A late budget cutoff for decorative pairs doesn't invalidate completed
            # high-priority tests. Changed visibility or objects require confirmation.
            confirmed=same and r.get("high_complete") and old.get("inventory")==r.get("inventory")
            changed_inventory=old.get("inventory")!=r.get("inventory")
            if prior and not confirmed and (not same or changed_inventory or r["partial"] or r["total"]>len(r["findings"])):
                missing=[item for item in prior if not any(item[:4]==f[:4] for f in r["findings"])]
                if missing:r["pending"]=missing[:12]
        reports[editor]=r
    if reports:data["technical"]=reports

def concise(data):
    summary={}
    for editor,r in data.get("technical",{}).items():
        brief={k:r[k] for k in ("revision","scene","mode","objects","checked","total","stale","partial","previous","high_complete") if k in r}
        rows=r.get("findings",[])
        # Include distinct problem types even if one mirrored assembly creates many contacts.
        first={}
        for item in rows:first.setdefault(item[1],item)
        brief["inspect"]=(list(first.values())+[v for v in rows if v not in first.values()])[:8]
        if r.get("pending"):brief["unconfirmed_previous"]=r["pending"][:4]
        summary[editor]=brief
    return summary


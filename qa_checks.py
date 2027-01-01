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
    if isinstance(raw.get("resources"),dict):
        out["resources"]={k:number(raw["resources"][k]) for k in ("external","duplicates","loaded","unloaded","decoded_mib","limited") if k in raw["resources"]}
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
                def keys(scan):
                    return {(k,*sorted((a,b))) for _,k,a,b,_ in scan.get("findings",[]) if a and a!="…" and b!="…"}
                before,after=keys(old),keys(r)
                r["delta"]=dict(added=len(after-before),repeated=len(before&after),absent=len(before-after))
            # Missing or truncated evidence must not silently clear severe unresolved flags.
            resolved={v["index"] for v in old.get("review",[]) if v["addressed"] and not v.get("prior")}
            prior=[item for i,item in enumerate(old.get("pending",[])) if not any(v.get("prior") and v["index"]==i and v["addressed"] for v in old.get("review",[]))]
            prior.extend(item for i,item in enumerate(old["findings"]) if i not in resolved and required(focus(data,editor),item))
            # A late budget cutoff for decorative pairs doesn't invalidate completed
            # high-priority tests. Changed visibility or objects require confirmation.
            confirmed=same and r.get("high_complete") and old.get("inventory")==r.get("inventory")
            changed_inventory=old.get("inventory")!=r.get("inventory")
            if prior and not confirmed and (not same or changed_inventory or r["partial"] or r["total"]>len(r["findings"])):
                missing=[item for item in prior if not any(item[:4]==f[:4] for f in r["findings"])]
                if missing:r["pending"]=missing[:12]
        reports[editor]=r
    if reports:data["technical"]=reports


UI_SIGNALS={"no-input-module","ui-outside","ui-clipped","button-raycast","no-raycaster","no-events","canvas-group","zero-ui"}

def focus(data,editor):
    task=str(data.get("task",""))
    if editor=="unity":
        if re.search(r"\b(?:ui|hud|ugui|canvas|menu|button|layout|uitoolkit)\b|интерфейс|кноп|меню|экран|панел|вёрст|верст|навиг|окно|окна",task,re.I):
            return "ui"
        if re.search(r"сохран|списан|покуп|save|purchase|баланс|инвентар",task,re.I):
            return "state"
        return "runtime"
    if re.search(r"аним|движ|поз[ауы]|риг|animation|rigg|motion",task,re.I):return "motion"
    if (re.search(r"материал|текстур|шейдер|освещ|shader|material|texture|lighting",task,re.I)
        and not re.search(r"модел|геометр|собер|форма|зазор|model|assembly|geometry|mesh",task,re.I)):
        return "surface"
    return "geometry"

METHODS={
    "ui":"For purchases, inventory and settings compare state before, after and on reload. Check layout at actual and smallest requested sizes, scrolling, occlusion, keyboard focus, one click → one expected action. Test in Play only if authorized. No UI Toolkit coverage from uGUI scans.",
    "state":"Compare before → one action → after → reload before further input. Verify persistence and event count against expected values.",
    "runtime":"Reproduce the requested behavior, observe state changes, check console and regressions. Static checks alone do not prove Play behavior.",
    "motion":"Check rest, extremes and transitions. Measure independent world-space contacts and drift, not just driver expressions. Report unique samples separately from playback length.",
    "surface":"Inspect UV seams, texture scale, shader inputs and lighting in a neutral preview. Report geometry separately from appearance.",
    "geometry":"For flexible attachments trace both endpoints, path around each fastener, tension and seating against the reference. Check clearances and intended contacts from two directions. Prefer measurements or a targeted section, no beauty renders."
}

def ranked(data,editor,r):
    mode=focus(data,editor)
    def key(item):
        priority,kind,a,b,_=item
        relevant=kind in UI_SIGNALS if mode=="ui" else kind=="small-decal" if mode=="surface" else kind not in UI_SIGNALS
        return (priority!=0,not relevant,priority,kind not in ("ui-outside","ui-clipped","contour","invalid-driver"))
    rows=sorted(r.get("findings",[]),key=key)
    # Show one example per distinct check before repeating contacts on the same assembly.
    first=[];more=[];seen=set()
    for row in rows:
        group=(row[0],row[1],row[2].lower().split(" _ ")[0] if row[1]=="cross" else "")
        (more if group in seen else first).append(row)
        seen.add(group)
    return sorted(first+more,key=lambda f:(not required(mode,f),f[0]!=0))

def required(mode,item):
    if mode=="ui":
        return item[1] in UI_SIGNALS and item[0]<=1 or item[1]=="missing-script" and item[0]==0
    if mode=="surface":return item[0]==0 and item[1]=="contour"
    return item[0]==0

def evaluate(data):
    """Compute the review queue from trusted receipts. Acknowledgement never erases measurements."""
    checks={c["id"]:c for c in data.get("quality_checks",[])}
    for editor,r in data.get("technical",{}).items():
        mode=focus(data,editor)
        r["focus"]=mode
        r["review"]=[]
        if not r.get("receipt"):continue
        # Duplicate object names can occur in Unity. Do not issue duplicate IDs for the same observation.
        queue=[]
        seen=set()
        for prior,items in ((False,ranked(data,editor,r)),(True,r.get("pending",[]))):
            for item in items:
                signature=tuple(item)
                if required(mode,item) and signature not in seen:
                    queue.append((prior,item))
                    seen.add(signature)
        r["review_count"]=len(queue)
        for prior,item in queue[:5]:
            pr,kind,a,b,n=item
            idx=r["pending" if prior else "findings"].index(item)
            suffix=("prior" if prior else "")+str(idx)
            key=f"qa_{editor}_{r['receipt']}_{suffix}"
            claim=checks.get(key,{})
            evidence=claim.get("evidence","").strip()
            # Acknowledgements apply only to this measurement, never a later scene.
            labels=[x for x in (a,b) if x and x!="…"] or [kind]
            addressed=(claim.get("state")=="verified" and len(evidence)>=16 and
                       any(label.casefold() in evidence.casefold() for label in labels) and
                       not any(not x["match"] for x in claim.get("comparisons",[])))
            r["review"].append(dict(id=key,index=idx,prior=prior,addressed=addressed,category=editor+"."+str(kind)))

def outcome_report(data):
    """Agent observations, never a claim that Studio ran the stated test."""
    spec=data.get("spec") or {}
    rows=spec.get("outcomes")
    if not spec.get("webProject") or not isinstance(rows,list):
        return []
    checks={c["id"]:c for c in data.get("quality_checks",[])}
    report=[]
    for row in rows[:32]:
        if not isinstance(row,dict) or not isinstance(row.get("id"),str):
            continue
        key="outcome."+row["id"]
        claim=checks.get(key,{})
        evidence=claim.get("evidence","").strip()
        state="open"
        if row.get("blocked") or claim.get("state")=="blocked":
            state="blocked"
            evidence=str(row.get("blocked") or evidence)
        elif (claim.get("state")=="verified" and len(evidence)>=16
              and evidence not in (row.get("action"),row.get("check"),row.get("title"))
              and all(x["match"] for x in claim.get("comparisons",[]))):
            state="verified"
        report.append(dict(id=key,target=str(row.get("title",row["id"]))[:160],state=state,evidence=evidence,comparisons=claim.get("comparisons",[])))
    return report


def outstanding(data):
    signals=[v["id"] for r in data.get("technical",{}).values()
             for v in r.get("review",[]) if not v["addressed"]]
    if (data.get("spec") or {}).get("outcomeEvidence") is True:
        signals.extend(r["id"] for r in outcome_report(data) if r["state"]!="verified")
    return signals+[c["id"] for c in data.get("quality_checks",[]) if any(not x["match"] for x in c.get("comparisons",[]))]

def needs_review(r):
    if r.get("stale"):return True
    if "review" not in r:return bool(r.get("pending") or any(f[0]==0 for f in r.get("findings",[])))
    return r.get("review_count",0)>len(r["review"]) or any(not v["addressed"] for v in r["review"])

def concise(data):
    summary={}
    for editor,r in data.get("technical",{}).items():
        brief={k:r[k] for k in ("revision","scene","mode","objects","checked","total","stale","partial","previous","high_complete","review_count","delta","focus") if k in r}
        rows=ranked(data,editor,r)
        brief["inspect"]=rows[:8]
        if r.get("resources"):
            brief["resources"]=r["resources"]
            if r["resources"].get("duplicates"):
                brief["resource_note"]="Repeated external image paths and settings. Decoded MiB estimates loaded pixel buffers only. Inspect users and variants before merging. Never purge blindly."
        decals=[(f[2],f[4]) for f in rows if f[1]=="small-decal"]
        if decals:brief["texture_short_side_px"]=decals[:4]
        brief["method"]=METHODS[focus(data,editor)]
        if r.get("review"):
            brief["review"]={v["id"]:r["pending" if v.get("prior") else "findings"][v["index"]][1:4] for v in r["review"]
                             if not v["addressed"]}
        if r.get("pending"):brief["unconfirmed_previous"]=r["pending"][:4]
        summary[editor]=brief
    return summary

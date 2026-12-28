"""Compute local quality trends from existing journals. Never persist a second copy."""
from collections import Counter
from contextlib import closing
import json
import re
import sqlite3


def report(path, project=None):
    counters = {k: Counter() for k in ("states","guides","skills","reported","failed","unknown","repeat","remarks","topics")}
    n = calls = 0
    if not path.exists():
        return dict(tasks=0,calls=0,**counters)
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "revisions" not in tables:
            return dict(tasks=0,calls=0,**counters)
        rows=db.execute("""SELECT project,state,body FROM revisions r WHERE
            (? IS NULL OR project=?) AND rev=(SELECT max(rev) FROM revisions WHERE project=r.project)
            ORDER BY ts DESC LIMIT 100""",(project,project))
        for key,state,body in rows:
            n+=1
            counters["states"][state if state in ("done","active","prepared","blocked") else "other"]+=1
            try:data=json.loads(body)
            except ValueError:data={}
            if not isinstance(data,dict):data={}
            spec=data.get("spec")
            if not isinstance(spec,dict):spec={}
            hints=spec.get("hints")
            if not isinstance(hints,dict):hints={}
            for kind,ids in (("guides",spec.get("guides")),("skills",hints.get("skills")),("reported",data.get("skills"))):
                if isinstance(ids,list):
                    counters[kind].update({i for i in ids if isinstance(i,str) and re.fullmatch("[a-z][a-z0-9-]{1,64}",i)})
            if {"runs","receipts"}<=tables:
                previous=None
                for run,tool,status in db.execute("""SELECT run,tool,status FROM receipts JOIN runs ON runs.id=receipts.run
                    WHERE runs.task=? ORDER BY receipts.id DESC LIMIT 2000""",(key,)):
                    calls+=1
                    if not isinstance(tool,str) or not re.fullmatch(r"(blender|unity|babylon)\.[a-zA-Z0-9_]{1,80}",tool):
                        tool="other"
                    if status in ("failed","unknown"):counters[status][tool]+=1
                    if previous==(run,tool):counters["repeat"][tool]+=1
                    previous=(run,tool)
            if "critic_remarks" in tables:
                for status,text in db.execute("SELECT state,text FROM critic_remarks WHERE task=?",(key,)):
                    counters["remarks"][status if status in ("open","resolved","dismissed","disputed","fixed","closed") else "other"]+=1
                    if status in ("dismissed","disputed"):continue
                    for topic,pattern in (("Свет","свет|тен[ьи]|light|shadow"),("Материалы","материал|текстур|texture|material"),("Форма","геометр|силуэт|пропорц|mesh|shape"),("Интерфейс","кнопк|шрифт|интерфейс|label|layout"),("Движение","анимац|движен|motion|animation")):
                        if re.search(pattern,str(text),re.I):counters["topics"][topic]+=1
    return dict(tasks=n,calls=calls,**{k:dict(v.most_common(12)) for k,v in counters.items()})

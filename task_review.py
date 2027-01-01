"""Read-only review of the current task. Never closes a run or infers success from a tool call."""
import json
import re


def exact_visual(task):
    if re.search(r"не (?:нужн\w*|требуется) (?:точн\w* )?(?:сходств|копи)|без (?:точного )?сходства|не (?:копируй|повторяй)|только для вдохновения|inspiration only|no (?:exact )?(?:match|replica)",str(task),re.I):
        return False
    if re.search(r"дуэл|pvp|игра\b|game\b|мультипле|multiplayer|матч|бой\b|битв|соотношени|формат кадра|aspect ratio|квадратн\w* кадр",str(task),re.I) and not re.search(r"копи|оригинал|replica|референс",str(task),re.I):
        return False
    return bool(re.search(r"как на (?:фото|референсе)|повтори\w* (?:по )?(?:фото|референс|оригинал)|(?:сходств\w*|соответств\w*) (?:с |по )?(?:оригинал|референс|фото)|реплик\w* (?:по |с )?(?:фото|оригинал|референс)|копи[юия] по фото|match (?:the )?(?:photo|reference)|(?<!\d)1\s*[:кkв]\s*1(?!\d)|точн\w* копи|как в оригинале|exact replica|pixel.perfect|один в один",str(task),re.I))


def text(value, limit=180):
    if not isinstance(value, str):
        return ""
    if re.search(r"(?i)MCP-CONNECT|MCP-WEB-V1|BRIDGE_TOKEN|sk-[\w-]{12,}|bearer\s+\S+|https?://\S+#[\w-]{16,}", value):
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
    return dict(technical=data.get("technical",{}),similar=similar(db,name),**assessment(data,marks),quality=quality,unlinked=requests(db,name,data), total=len(plan), done=len(done), open=active[:8], blocked=blocked[:6],
                no_evidence=unproven[:6], removed=missing[:4], repeated=repeated,
                unanswered=pending[:10], uncertain=unknown[:5],
                verified=text(data.get("verified"),400), next=text(data.get("next"),320))


def advice(report, final=False):
    # Compact and advisory only. Never turn a stale checklist into an instruction to undo edits.
    reasons = []
    for editor,scan in report.get("technical",{}).items():
        if scan.get("stale") or scan.get("pending"):
            reasons.append(editor+": earlier checks unconfirmed. Inspect changed parts before claiming fixes.")
        if scan.get("review"):
            todo=[v["id"] for v in scan["review"] if not v["addressed"]]
            if todo:reasons.append(editor+": check "+("P0 " if any(f[0]==0 for f in scan.get("findings",[])) else "")+", ".join(todo)+" before finish. Inspect the affected state. Use quality_checks for intentional contacts with observed evidence.")
        elif any(x[0]==0 for x in scan.get("findings",[])):
            reasons.append(editor+": P0 candidates. Verify functional clearance or structural faults now. Repair confirmed faults before polishing. No global pass from a local image.")
    differences=[dict(id=c["id"],**x) for c in report.get("criteria",[]) for x in c.get("comparisons",[]) if not x["match"]]
    if differences:
        reasons.append("Measured state differs from expected. Verify the first mismatch before dependent work. Do not rely on a visual PASS for this check.")
    if report.get("rethink"):
        reasons.append(RETHINK)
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
        if any(c.get("state")=="unproven" for c in report.get("criteria",[])):
            reasons.append("Generic pass claims need observed evidence. State the actual outcome or report it unverified.")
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
    return dict(advice=" ".join(reasons),differences=differences[:8],attempts=report.get("attempts",[]),quality=report.get("quality",[])[:8], **{k: report[k][:3] for k in
        ("removed","blocked","uncertain","no_evidence","unanswered","open","unlinked") if report[k]})


# Compose independent checks. Existing tasks and non-AI workflows use the same contract.
RULES = (
    ("identity",r"копи[яию]|референс|по фото|как на фото|replica|ликенесс|likeness|reference image|один в один",
     "Сходство", "Сопоставить позу и ракурс. Сверить силуэт и отличительные детали крупно, указать оставшиеся различия."),
    ("anatomy",r"\b(?:попуга|волнисти[кч]|птиц|животн|кошк|собак|лошад|звер|ворон[ауые]|bird|budgie|parrot|animal|dog\b|cat\b)\w*",
     "Анатомия", "Уточнить вид по исходникам. Проверить профиль головы, глаза, опору, суставы и направление покрова по зонам."),
    ("portrait",r"портрет|челове[кч]|лицо|лица\b|portrait|human face",
     "Лицо", "Сравнить профиль, посадку глаз, веки и характерные пропорции при близком выражении и перспективе."),
    ("surface",r"реалис|фотореал|pbr|материал|оперени|шерст|texture|фактур|photoreal|realistic",
     "Материалы", "При сопоставимом свете проверить масштаб структуры, переходы, отражения, повторы и контактные тени."),
    ("motion",r"\bриг(?:ом|а|у|е|и|гинг\w*)?\b|анимац|морган|движени|скелет|взмах|\brig(?:ged|ging)?\b|animation|blink",
     "Движение", "Сравнить покой, промежуточную и крайнюю позы, контакт, деформации и возврат. Проверить последовательность во времени."),
    ("ui",r"интерфейс|меню|кнопк|адаптив|вёрстк|верстк|\bui\b|\bhud\b|layout|button|screen size",
     "Интерфейс", "Проверить размеры окна, длинный текст, фокус и доступность действия. Пройти изменённый сценарий и выход из него."),
    ("behavior",r"геймпле|механик|игр[ауыое]\b|управлени|логик|физик|клик|сохранени|gameplay|\bgame\b|click|physics|input|script|скрипт",
     "Поведение", "Зафиксировать исходное состояние, действие, ожидаемый и фактический результат. Повторить после сброса и проверить крайний случай."),
    ("transfer",r"импорт|экспорт|пере[вн]е[зс]ти|перенос|\b(?:glb|gltf)\b|fbx|import|export",
     "Перенос", "Открыть результат в разрешённой целевой среде, сверить масштаб, оси, материалы, ссылки и сохранность нужных свойств."),
    ("regression",r"исправ|почин|баг|ошибк|не работа|доработ|fix\b|bug\b|regression|repair",
     "Регрессия", "Воспроизвести исходную проблему. Проверить тот же случай после изменения и соседний рабочий сценарий."),
)


def criteria(data):
    spec=data.get("spec")
    spec=spec if isinstance(spec,dict) else {}
    hints=spec.get("hints")
    hints=hints if isinstance(hints,dict) else {}
    plan=hints.get("plan")
    goal=str(data.get("task") or spec.get("task") or "")
    engine=str(spec.get("engine","")).lower()
    if engine=="auto":
        engine=str(hints.get("editor","")).lower()
    if spec.get("mode")=="audit" or (spec.get("mode")=="auto" and hints.get("mode")=="audit"):
        return [dict(id="audit",title="Анализ",test="Проверять только чтением. Отделить наблюдения от предположений, указать источник и ограничения.")]
    tests={}
    def add(key,title,test):
        tests[key]=dict(id=key,title=title,test=test)
    if isinstance(plan,dict) and text(plan.get("checks")):
        add("brief","Критерии задания",text(plan["checks"],300))
    for key,pattern,title,check in RULES:
        subject=re.sub(r"\b(?:резервн|запасн|страховочн)\w*\s+копи\w*","",goal,flags=re.I) if key=="identity" else goal
        if re.search(pattern,subject,re.I):
            add(key,title,check)
    if re.search(r"(?<!\d)1\s*[:кkв]\s*1(?!\d)",goal,re.I) and not re.search(r"дуэл|бой\b|pvp|матч|aspect|соотношени|формат",goal,re.I):
        add("identity",*RULES[0][2:])
    if engine in ("unity","both") and re.search(r"перезагруз|перезапуск|повторн\w* (?:вход|загруз)|reload|restart",goal,re.I):
        add("behavior",*RULES[6][2:])
        add("transition","После загрузки","Сравнить состояние сразу после одного действия и после загрузки до следующего ввода с ожидаемым по задаче.")
    if "identity" in tests and "anatomy" in tests:
        add("markings","Индивидуальные признаки","Сверить форму и расположение отметин, рельеф вокруг глаз и границы покрова. Совпадения вида и цветов недостаточно.")
    if engine=="both":
        engine="blender-unity"
    if "unity" in engine and ("behavior" in tests or "ui" in tests or "motion" in tests):
        add("unity","Unity","Проверить в Play Mode при разрешении, сравнить Console до и после, повторить вход. Отделить ошибки компиляции от поведения.")
    if "babylon" in engine:
        add("babylon","Babylon.js","Проверить сцену в рантайме, камеру и загрузку ресурсов после повторного открытия. Для интерактива проверить ввод и resize.")
    if "blender" in engine and spec.get("save") and not ("behavior" in tests and len(tests)==1):
        add("blender","Blender","Проверить сохранённую копию без потери открытой сцены. Проверить внешние зависимости и изменённые объекты.")
    if not tests:
        add("outcome","Результат","Проверить запрошенное изменение в целевой среде и записать конкретное наблюдение.")
    return list(tests.values())



def review_plan(spec):
    """Local consistency checks. Never treat an AI suggestion as a new requirement."""
    if not isinstance(spec,dict):return []
    hints=spec.get("hints")
    if not isinstance(hints,dict):return []
    task=str(spec.get("task") or "")
    engine=spec.get("engine","auto")
    if engine=="auto":engine=hints.get("editor")
    if engine not in ("both","blender","unity"):return []
    generated="\n".join(str(v) for k in ("plan","production") if isinstance(hints.get(k),dict)
                        for v in hints[k].values() if isinstance(v,str))
    if not generated.strip():return []
    warnings=[]
    def warn(key,title,test):
        warnings.append(dict(id=key,title=title,test=test))
    if spec.get("mode")=="audit" or (spec.get("mode")=="auto" and hints.get("mode")=="audit"):
        if re.search(r"play mode|запуст|воспроизвед|перезапуск|runtime|прогон",generated,re.I):
            warn("readonly","Только анализ","Проверить пути вызовов и сохранённые данные чтением. Динамические тесты описать как непроведённые. Не запускать проект.")
        return warnings
    # Match explicit actions, not mentions such as "no final render".
    positive=re.sub(r"(?i)\b(?:no|never|without|do not|без|не)\s+(?:(?:new|a|final|full|any|high.quality|финальн\w*|нов\w*)\s+){0,3}(?:render\w*|рендер\w*)","",generated)
    if re.search(r"без (?:любых |новых )?рендер|не рендер|no renders?\b|do not render",task,re.I) and re.search(r"рендер(?:ить|инг|ы|а)?\b|отрендер|render(?:ing|s)?\b",positive,re.I):
        warn("render","Исключить рендер","Пользователь ограничил рендеры. Использовать доступную геометрию, существующие кадры и измерения. Не запускать новый рендер вопреки заданию.")
    if engine in ("both","blender"):
        if re.search(r"по фото|как на фото|референс|reference|from (?:the )?photo",task,re.I) and re.search(
                r"тр[её]х видах|вид(?:ы)? сверху|front orthographic|front, side|orthographic views|side and top|opposite side|задн\w+ вид|другой стороне",generated,re.I):
            warn("views","Сверить ракурсы","Сначала открыть исходники. Сравнивать только показанные стороны и позы. Скрытые стороны проверить на правдоподобие и отметить как предположения.")
        if re.search(r"перекры|пересеч|закрыв|заслон|сквозь|читаб|нечита|occlu|clip(?:ping)?\b",task,re.I):
            method="через blender detail, сопоставив blocked_by и crossing_candidates" if spec.get("save") else "по геометрии в памяти без записи файлов"
            warn("fit","Отличить перекрытие от пересечения",f"Проверить целевую деталь с нужного направления {method}. После правки повторить по той же оси. Не менять текст для маскировки препятствия.")
    if engine in ("both","unity") and re.search(r"перезагруз|перезапуск|повторн\w* (?:вход|загруз)|reload|restart",task,re.I):
        warn("transition","Проверить переход состояния","Записать состояние до действия, сразу после одного действия и после загрузки до следующего ввода. Сравнить с ожидаемым по задаче. Не добавлять второе действие в исходную проверку.")
    units=r"(?<![\w.])\d+(?:[.,]\d+)?\s*(?:%|мм\b|см\b|mm\b|cm\b|px\b)"
    values=lambda s:{re.sub(r"\s+","",v.lower()).replace(",",".").replace("мм","mm").replace("см","cm") for v in re.findall(units,s,re.I)}
    if values(generated)-values(task):
        warn("limits","Перепроверить числа из ТЗ","Дополнительные численные пороги из плана требуют источника. Использовать условия пользователя или измерения в проекте. Не вводить произвольный допуск.")
    return warnings


def apply_plan_review(prompt,spec):
    # Leave the serialized task and connection line byte-for-byte intact.
    warnings=review_plan(spec)
    if not warnings:return prompt
    return ("Studio · сверка ТЗ. Задание пользователя и разрешения имеют приоритет над подсказками.\n"
            +"\n".join("- "+v["test"] for v in warnings)+"\n\n"+prompt)


def compare_observations(rows):
    """Exact scalar comparisons only. No coercion of booleans, expressions or string numbers."""
    import math
    if not isinstance(rows,list) or not 1<=len(rows)<=8:
        raise ValueError("comparisons expects 1..8 {label,expected,actual} observations")
    result=[]
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get("label"),str) or not 1<=len(row["label"].strip())<=80:
            raise ValueError("comparison label must be 1..80 characters")
        a,b=row.get("expected"),row.get("actual")
        def scalar(x):
            if type(x) is bool:return "bool"
            if type(x) is int and abs(x)<=9007199254740991 or type(x) is float and math.isfinite(x):return "number"
            if isinstance(x,str) and 0<len(x.strip())<=100:return "text"
            raise ValueError("expected and actual must be finite numbers, booleans or short nonempty strings")
        same=scalar(a)==scalar(b) and a==b
        display=lambda x:text(x,100) if isinstance(x,str) else x
        result.append(dict(label=text(row["label"],80),expected=display(a),actual=display(b),match=same))
    return result


def assessment(data,marks):
    """A receipt is evidence of an attempt. No local heuristic certifies a deliverable."""
    tests={r["id"]:r for r in criteria(data)}
    retry=[]
    stalled=[]
    attempts=[]
    for check in data.get("quality_checks",[]):
        key=check["id"]
        e=text(check.get("evidence"),300)
        row=tests.setdefault(key,dict(id=key,title=text(check["target"],80),test=text(check["target"])))
        weak=not e or re.fullmatch(r"(ok|pass(ed)?|done|готово|да|проверено|работает|test passed|успешно|[-—.]+)[.! ]*",e,re.I)
        row.update(state="unproven" if weak and check["state"]=="verified" else check["state"],evidence=e)
        if check.get("comparisons"):
            row["comparisons"]=check["comparisons"]
        if check["state"]!="open":
            continue
        # Count distinct attempts only. Carrying the same issue through a mark is free.
        history=[]
        prev=text(check.get("previous"),240)
        if prev and prev!=e[:240]:
            history=[e[:240],prev]
        for snapshot in marks:
            old=next((v for v in snapshot.get("quality_checks",[]) if v["id"]==key),None)
            if not old or old["state"]!="open" or old["target"]!=check["target"]:
                break
            note=text(old.get("evidence"),240)
            if note and note not in history:
                history.append(note)
        if check.get("stalled"):
            stalled.append(key)
        if check.get("stalled") or len(history)>=2:
            retry.append(key)
        if len(history)>=2:
            attempts.append(dict(id=key,previous=history[1],current=history[0]))
    import qa_checks
    return dict(outcomes=qa_checks.outcome_report(data),stalled=stalled,plan_review=review_plan(data.get("spec")),criteria=list(tests.values()),rethink=retry,attempts=attempts[:4])


RETHINK = ("Repeated unresolved result. Isolate the cause with a discriminating test. "
           "If the same defect persists, keep the best working version and try a different method on a copy. "
           "Compare under identical conditions and keep the safer improvement. Do not repeat identical edits or paid submissions.")

def similar(db,name,notify=False):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='review_signals'").fetchone():
        return ""
    row=db.execute("""SELECT sample,told,prefs FROM review_signals JOIN critic_settings USING(task)
        WHERE task=? AND similar=1 AND started=(SELECT max(started) FROM runs WHERE task=?)""",(name,name)).fetchone()
    if not row or (notify and row[1]):
        return ""
    try:
        prefs=json.loads(row[2])
        if prefs.get("mode")!="auto" or not prefs.get("discover") or (notify and not prefs.get("auto_send")):
            return ""
    except (AttributeError,ValueError,TypeError):
        return ""
    if notify:
        db.execute("UPDATE review_signals SET told=1 WHERE task=?",(name,))
    return row[0]


def next_tip(db,name,run,data):
    """Piggyback on the normal inbox poll. No new RPC, charge or task revision."""
    if data.get("close_request") or data.get("state")!="active":return
    # Keep the hot path bounded. A new session starts its own sequence.
    last=db.execute("SELECT ts FROM revisions WHERE project=? ORDER BY rev DESC LIMIT 1",(name,)).fetchone()
    if not last:return
    anchor=last[0]
    recent=db.execute("""SELECT r.tool,r.status,d.reason FROM receipts r
             LEFT JOIN diagnostics d ON d.receipt=r.id WHERE r.run=? AND r.started>?
             ORDER BY r.id DESC LIMIT 8""",(run,anchor)).fetchall()
    if not recent or recent[0][1]=="running":return
    tool,status,reason=recent[0]
    if status=="unknown" or reason=="timeout":
        kind="uncertain"
        tip="Outcome uncertain. Inspect editor state, jobs and saved files before replaying a write. Reuse existing output."
    elif status=="failed" and len(recent)>1 and tuple(recent[1])==tuple(recent[0]):
        kind="retry"
        tip=("Repeated size limit. Split the transfer or use unity push for project scripts." if reason=="size_limit" else
             "Two similar tool failures. Inspect the exact error and current state, isolate a small reproducer and change the failing method before retrying.")
    elif len(recent)>=6 and not data.get("quality_checks") and not items(data):
        kind="stage"
        engine=tool.split(".",1)[0]
        test={"unity":"Check one action, reset and repeat in the authorized runtime. No render for logic.",
              "babylon":"Check the active scene, console and one interaction before expanding.",
              "blender":"Check the risky joint first with blender detail DIR OBJECT. Reuse the local sheet. No final render for review."}.get(engine,"Verify one risky assumption first.")
        tip=test+" Record actual evidence in session mark with a short plan. Continue independent work."
    else:return
    prior=db.execute("SELECT run,anchor FROM review_tips WHERE task=? AND kind=?",(name,kind)).fetchone()
    if prior and prior[0]==run and (prior[1]==anchor or kind=="stage"):return
    db.execute("INSERT OR REPLACE INTO review_tips VALUES(?,?,?,?)",(name,kind,run,anchor))
    return dict(id=0,kind="local_check",reply_required=False,text=tip)

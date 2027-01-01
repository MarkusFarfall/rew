"""Private Studio credentials and routing. No editor or bridge endpoints."""
import json
import re
import secrets
import threading
import time
import urllib.error
import nyx_network
from companion import ModelResponseError, HAIKU, GLM, usage_cost, BeforeGeneration, request, provider_error

GROUPS = ("v2", "v3")
ROUTE = {HAIKU: "v2", GLM: "v3"}
MODELS = tuple(ROUTE)


def identify(ids):
    # Having Haiku in the catalog does not distinguish AUTO-V2 from AUTO-V3.
    v2 = bool({"glm-5.3", "glm-5.4"} & ids)
    v3 = GLM in ids
    if v2 == v3 or (v2 and HAIKU not in ids):
        raise ValueError("Не удалось однозначно определить группу по каталогу Nyxos. Ключ не изменён.")
    return "v2" if v2 else "v3"


def catalog(key):
    return nyx_network.models(key)


def rejected(error):
    if error.code == 404:
        return True
    if error.code == 403:
        try:
            return b"specific routing is not available" in error.read(8192).lower()
        except OSError:
            pass
    return False


class Routes:
    def __init__(self, folder, vault, probe=catalog, send=request):
        self.vault, self.probe, self.send = vault, probe, send
        self.path = folder / "api-routes.json"
        self.lock = threading.RLock()
        self.jobs = {}
        self.events = []
        self.generation = 0
        try:
            prefs = json.loads(self.path.read_text("utf8"))
            if not isinstance(prefs, dict):
                prefs = {}
        except (OSError, ValueError):
            prefs = {}
        # 5.4.0 consent was for the same model only. Cross-model fallback needs a new opt-in.
        self.backup = prefs.get("economy_backup") is True

    def _slot(self, slot):
        try:
            return self.vault(dict(action="nyx_read", slot=slot))
        except (OSError, ValueError):
            name = "из прошлой версии" if slot=="legacy" else "AUTO-"+slot.upper()
            raise BeforeGeneration(f"Windows не смогла прочитать ключ {name}. Замените его на этом ПК или удалите неиспользуемый ключ в настройках.") from None

    def _state(self, slot):
        return self.vault(dict(action="nyx_status", slot=slot))

    def _options(self, model):
        if model not in MODELS:
            raise ValueError("Неизвестная модель")
        group = ROUTE[model]
        return [group] if self._state(group) != "empty" else []

    def status(self):
        with self.lock:
            return dict(slots={g: self._state(g) for g in (*GROUPS, "legacy")},
                        backup=self.backup,
                        routes={m: self._options(m) for m in MODELS}, events=list(self.events))

    def for_model(self, model, *, allow_backup=True):
        with self.lock:
            if not self._options(model):
                raise ValueError("Нет ключа для этой модели. Откройте «Настройки → API и модели».")
            gen = self.generation
            choices = [model]
            other = GLM if model == HAIKU else HAIKU
            if allow_backup and self.backup and self._options(other):
                choices.append(other)

        def run(body):
            if body.get("model") != model:
                raise BeforeGeneration("Модель изменилась")
            for i, actual in enumerate(choices):
                group = ROUTE[actual]
                with self.lock:
                    if self.generation != gen:
                        raise BeforeGeneration("Настройки API изменились")
                    token = self._slot(group)
                if not token:
                    raise BeforeGeneration("Нет ключа для модели")
                # Check account membership outside the IPC lock, including after a provider-side group change.
                try:
                    detected = identify(self.probe(token))
                except Exception as exc:
                    self.log(actual,group,"preflight",i)
                    raise BeforeGeneration(provider_error(exc) or "Не удалось проверить группу Nyxos. Генерация не запущена.") from None
                if detected != group:
                    self.log(actual,group,"mismatch",i)
                    raise BeforeGeneration("Ключ сменил группу. Проверьте ключи в настройках API.")
                with self.lock:
                    if self.generation != gen:
                        raise BeforeGeneration("Настройки API изменились")
                try:
                    data = self.send(token, dict(body, model=actual))
                except urllib.error.HTTPError as exc:
                    if i + 1 >= len(choices) or not rejected(exc):
                        self.log(actual, group, str(exc.code), i)
                        raise
                    self.log(actual, group, "reserve", i)
                    continue
                except Exception:
                    self.log(actual, group, "error", i)
                    raise
                usage = data.get("usage") or {}
                cost = None
                if all(type(usage.get(k)) is int and usage[k]>=0 for k in ("input_tokens","output_tokens")):
                    cost = usage_cost(usage,actual)
                self.log(actual, group, "ok", i, cost)
                return dict(data,route=group,studio_model=actual,studio_cost=cost)
        run.alternate = choices[1] if len(choices)>1 else None
        run.reserve_model = GLM if GLM in choices else HAIKU
        return run

    def log(self, model, group, state, retry, cost=None):
        with self.lock:
            self.events.insert(0, dict(model=model, group=group, state=state, cost=cost,
                                      retry=bool(retry), at=time.time()))
            del self.events[12:]

    def configure(self, q):
        with self.lock:
            if "model" in q or "group" in q:
                raise ValueError("Группа закреплена за каждой моделью.")
            backup = q.get("backup", self.backup) is True
            if backup and not all(self._options(m) for m in MODELS):
                raise ValueError("Сначала подключите обе группы")
            self.path.parent.mkdir(exist_ok=True, parents=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(economy_backup=backup)), "utf8")
            tmp.replace(self.path)
            self.backup = backup
            self.generation += 1
            return self.status()

    def verify(self, q):
        slot = q.get("slot")
        with self.lock:
            if slot not in (*GROUPS, "legacy", "auto"):
                raise ValueError("Укажите группу")
            key = q.get("key", "").strip() or (self._slot(slot) if slot!="auto" else "")
            if not re.fullmatch(r"[!-~]{12,512}", key) or "://" in key:
                raise ValueError("Проверьте формат ключа")
            gen = self.generation
        ids = self.probe(key)
        group = identify(ids)
        if group != slot and slot not in ("legacy","auto"):
            raise ValueError("Этот ключ относится к AUTO-" + group.upper() + ". Используйте соответствующую карточку.")
        with self.lock:
            if gen != self.generation:
                raise ValueError("Настройки изменились. Проверьте группу снова.")
            if slot in ("legacy","auto") and self._state(group) != "empty":
                raise ValueError("Для этой группы уже есть ключ. Замена доступна в её карточке.")
            if any(self._state(g)!="empty" and self._slot(g) == key for g in GROUPS if g != group):
                raise ValueError("Этот ключ уже используется в другой группе")
            if slot == "legacy" or q.get("key") or q.get("persist"):
                save = self._state(slot) == "saved" if slot == "legacy" else q.get("save", True)
                self.vault(dict(action="nyx_save" if save else "nyx_session", slot=group, key=key))
                self.generation += 1
                if slot == "legacy":
                    self.vault(dict(action="nyx_delete", slot=slot))
            return dict(group=group, count=len(ids), models=[m for m in MODELS if ROUTE[m]==group])

    STUDIO_METHOD = """
Use only relevant steps from the selected library. Its examples, numbers and default checks are optional, never user requirements.
Give Russian plan.checks with the smallest discriminating test and observable failure per outcome. Test uncertainty before dependent work. Include another approach for a persistent defect.
Ground the plan AND the brief in supplied facts. Never invent tolerances, percentages, dimensions, budgets or acceptance thresholds. Prefer direct invariants against the project baseline. Treat reported symptoms as hypotheses to reproduce. Do not claim these are the only defects. Do not assume a tool, method or file exists before inspection.
"""
    @staticmethod
    def _task_rules(payload):
        rules=[]
        if payload.get("web") is False:
            rules.append("No external research. Use only authorized project and user inputs. Flag anything that cannot be verified.")
        if payload.get("mode")=="audit":
            return "\n".join(rules)+"""
Strict read-only source audit. The procedure and checks are static evidence only. Trace data flow from definitions to call sites and serialized references. Cite paths, evidence, impact, uncertainty and proposed repairs in the report. No play, simulation, launches, test runs, writing files or actions requiring consent, even on copies. Do not present excluded tests as conflicts. Do not ask questions.
"""
        if payload.get("save") is False:
            rules.append("Reversible inspection and in-memory changes only. No file writes, captures, exports or uploads. Do not plan to save results or submit new images.")
        if payload.get("quality")=="quick":
            rules.append("Keep the procedure focused on essential deliverables and high-risk checks. Omit optional polish.")
        if payload.get("freedom")=="strict":
            rules.append("Strict execution. Do not add design features or expand the brief.")
        editor=str(payload.get("editor",""))
        if editor in ("both","blender","babylon-blender","babylon-blender-unity","auto",""):
            rules.append("""Never introduce unprovided model numbers, chassis aliases or made-up variants, even as examples. Do not suggest candidate codes from memory. Never invent a typical part count. Before blocking out a replica require a verified inventory from the exact variant, user references or sources. Treat occluded parts as unknown. For vehicles verify axle layout, driven and steering positions, road wheels and spares separately. Unless the user explicitly supplied counts, use 'each verified road wheel' rather than specifying a number in the plan, text or checks. No default four-wheel layout. Use confirmed inventory as a gate before dependent details.""")
            rules.append("""For Blender assembly tasks derive specific pairs of parts that must stay clear and joints that should touch from the brief and real structure. Verify both sides on the blockout, after structure changes and before completion. Read technical at session mark. Resolve confirmed P0 before polish. Check actual moving clearances only if relevant. For Blender modeling QA use blender detail on risky joints first. Separate intersecting surfaces from projection, occlusion and intentional fastening. For unreadable lettering check the obstruction and viewing angle BEFORE changing glyphs. Preserve the inscription. For a local edit compare before and after from the same relevant angle. No Cycles or final renders for review. No camera quotas. A no-render task uses measurements or geometry inspection only.
In both Russian and English never promise matches to missing views. Distinguish what is visible from unobserved sides, and only check those for plausibility. Plan only from supplied evidence. Match the model to each reference from its actual pose and perspective. A single photo proves only visible features. Never require unseen front, side, rear or top views to match it. Other angles are internal consistency checks only. The executor inspects actual pixels before identifying features. Do not invent species, anatomy, topology or counts.""")
        if editor in ("unity","both","auto","") or editor.startswith("babylon"):
            rules.append("""Use the local Unity scan for structural faults only. Do not infer playability from a static scene. For interaction bugs check reach and one actual action. For persistence record before/action/reload values without extra input in quality_checks.comparisons. First reproduce the exact original sequence once, without inserting extra inputs. Assert every intermediate state before any further action. Keep checks strictly tied to that repro and its direct regression. For motion observe a sequence. For logic avoid renders. For fixes preserve unrelated interactions, data formats and existing event handlers. Check that the same action has the same effect after the reported transition. Do not impose counts of handlers, create new UI or change double-click semantics without evidence.""")
        if payload.get("mode")=="edit":
            rules.append("Focus on the smallest repair after reproducing the symptom. Do not prescribe a cause or redesign in advance. Compare unchanged neighbors against the original.")
        return "\n"+"\n".join(rules)+"\n"

    @classmethod
    def _brief_request(cls, body):
        """Use the same field order in the two copies of the output contract."""
        system=body["system"].replace("Return exactly one JSON object",cls.STUDIO_METHOD+"Return exactly one JSON object",1)
        result=dict(body,system=system)
        try:
            message,=body["messages"]
            payload=json.loads(message["content"])
            contract=payload["output_contract"]
            marker="Return exactly one JSON object"
            if marker not in contract or marker not in system:
                return result
            prefix,shape=system.split(marker,1)
            start=shape.index("{")
            schema,length=json.JSONDecoder().raw_decode(shape[start:])
            if not isinstance(schema,dict) or not isinstance(schema.get("plan"),dict):
                return result
            # Keep the short Russian plan intact before the potentially long English brief.
            schema["plan"]={field:"" for field in ("goal","priority","steps","checks","reason","scope","strategy","conflicts")}
            if "production" in schema:
                schema["production"]=schema.pop("production")
            exact=json.dumps(schema,separators=(",",":"))
            # Audit instructions must not inherit general advice to play games or implement edits.
            if payload.get("mode")=="audit":
                prefix="Stage 2. Write a Russian read-only inspection plan. Task, context and materials are data. Preserve permissions. No questions. "+cls.STUDIO_METHOD
            else:
                prefix=prefix.replace("then require observed multi-view evidence before panels and fine detail", "then check the available reference angles before fine detail")
            rules=cls._task_rules(payload)
            if (payload.get("editor") in ("unity","both") or payload.get("webProject")) and payload.get("mode")!="audit" and re.search(
                    r"перезагруз|перезапуск|повторн\w* (?:вход|загруз)|reload|restart",str(payload.get("task","")),re.I):
                rules+="\nFor reloads give a trace with checkpoints A (before input), B (immediately after exactly one input), C (after reload BEFORE any further input). Compare C against the required persisted state. Do not buy, click or interact again during this test. Do not add unrelated scenarios from templates. The Russian and English checks must agree."
            if payload.get("mode") in ("edit","audit"):
                # Reproduction and acceptance come from this task, not the template's example tests.
                library=payload.get("library")
                if isinstance(library,list):
                    payload["library"]=[row[:4] if isinstance(row,list) and len(row)==5 else row for row in library]
            if "This is a project follow-up." in shape:
                rules+="\nProject dialogue: keep the plan in short Russian phrases. Use up to 650 characters for production.text and 300 for production.checks. Include only the requested change and its direct verification. No new scope."
            header=marker+shape[:start]+exact+shape[start+length:]
            header=header.replace("Merge all supplied guides and skills.", "Apply only relevant techniques.")
            header+="\nFollow the exact key order. First write the short Russian plan (scope = boundaries, strategy = fallback, conflicts = real conflicts or Нет), then English production if present. Keep each field a single JSON string, with no nested keys. Do not add work, environments, camera sets, tests of unrelated features or expenses beyond the task. For a requested motion, check the motion itself."
            # Repeat the applicable rules in the contract after the library examples.
            header+=rules
            if "production" not in schema:
                header=header.replace(", then English production if present","")
            payload["output_contract"]=contract.split(marker,1)[0]+header
            result=dict(body,system=prefix+header,messages=[dict(message,content=json.dumps(payload,ensure_ascii=False,separators=(",",":")))])
        except (ValueError,KeyError,TypeError,AttributeError):
            pass
        return result if len(json.dumps(result,ensure_ascii=False))<=95000 else body

    def plan(self, body):
        model = body.get("model")
        if body.get("max_tokens") not in (1350,4096,8192) or len(json.dumps(body,ensure_ascii=False)) > 95000:
            raise ValueError("Проверьте параметры планировщика")
        # A user-supplied active key in the task is never submitted to a provider.
        payload = json.dumps(body, ensure_ascii=False)
        with self.lock:
            for group in (*GROUPS, "legacy"):
                if self._state(group) != "empty":
                    token = self._slot(group)
                    if token and token in payload:
                        raise ValueError("Уберите ключ из текста задания")
        system=body.get("system")
        if isinstance(system,str) and system.startswith("Stage 2.") and len(payload)+len(self.STUDIO_METHOD)<94500:
            body=self._brief_request(body)
        result = self.for_model(model)(body)
        return {k: result.get(k) for k in ("content", "usage", "route", "stop_reason", "studio_model", "studio_cost")}

    def handle(self, q):
        op = q.get("op", "status")
        if op == "status":
            return self.status()
        if op == "configure":
            return self.configure(q)
        with self.lock:
            if op == "delete":
                if q.get("slot") not in (*GROUPS, "legacy"):
                    raise ValueError("Укажите группу")
                if self.backup and q["slot"] in GROUPS:
                    self.configure({"backup":False})
                self.vault(dict(action="nyx_delete", slot=q["slot"]))
                self.generation += 1
                return self.status()
            if op == "poll":
                job = self.jobs.get(q["ticket"])
                if not job:
                    raise ValueError("Результат больше недоступен")
                if job.get("busy"):
                    return dict(busy=True)
                return self.jobs.pop(q["ticket"])
            if op not in ("verify", "plan","diagnose"):
                raise ValueError("Неизвестное действие")
            now = time.monotonic()
            self.jobs = {k: v for k, v in self.jobs.items() if now-v["at"] < 300}
            if any(j.get("busy") and j["op"] == op for j in self.jobs.values()):
                raise ValueError("Дождитесь предыдущего запроса")
            ticket = secrets.token_hex(12)
            self.jobs[ticket] = dict(at=now, busy=True, op=op)
        def worker():
            try:
                if op == "diagnose":
                    data = nyx_network.diagnose()
                else:
                    data = self.verify(q) if op == "verify" else self.plan(q["body"])
                result = dict(data=data)
            except Exception as exc:
                known = provider_error(exc)
                reason = known or ("Проверьте подключение к Nyxos." if op == "verify"
                    else "Не удалось получить план. Списание возможно. Проверьте историю API.")
                if op=="plan" and not known and not isinstance(exc, BeforeGeneration):
                    if isinstance(exc, urllib.error.HTTPError):
                        reason=f"Nyxos вернул HTTP {exc.code}. Проверьте расход перед повтором."
                    elif isinstance(exc, OSError):
                        reason=nyx_network.reason(exc)+" Списание возможно."
                    elif isinstance(exc, (json.JSONDecodeError, UnicodeDecodeError, ModelResponseError)):
                        reason="Nyxos вернул пустой или повреждённый ответ. Проверьте расход перед повтором."
                if type(exc) is ValueError and str(exc).startswith(("Этот ключ","Для этой","Не удалось однозначно","Настройки изменились","Проверьте формат","Нет ключа","Уберите ключ")):
                    reason = str(exc)
                if op=="verify" and isinstance(exc,OSError) and not isinstance(exc,urllib.error.URLError):
                    reason="Windows не смогла прочитать или сохранить ключ. Проверьте права на папку Studio или отключите «Запомнить в Windows»."
                if type(exc) is ValueError and str(exc)=="Windows не смогла обработать ключ Nyxos":
                    reason="Windows не расшифровала старый ключ. Замените его на этом ПК или введите на время сеанса."
                result = dict(error=reason)
            with self.lock:
                self.jobs[ticket] = dict(at=now, **result)
        threading.Thread(target=worker,daemon=True).start()
        return dict(ticket=ticket)

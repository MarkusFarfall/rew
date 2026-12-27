"""Private Studio credentials and routing. No editor or bridge endpoints."""
import json
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
from companion import HAIKU, GLM, GLM54, LUNA, Strict, request, provider_error

GROUPS = ("v2", "v3")
DEFAULTS = {HAIKU: "v2", LUNA: "v2", GLM54: "v2", GLM: "v3"}
MODELS = tuple(DEFAULTS)
KNOWN = {"v2": (HAIKU, GLM54, LUNA), "v3": (HAIKU, GLM, LUNA)}


def catalog(key):
    req = urllib.request.Request("https://api.nyxos.shop/v1/models",
                                 headers={"Authorization": "Bearer " + key})
    with urllib.request.build_opener(Strict).open(req, timeout=12) as r:
        return {item["id"] for item in json.loads(r.read(1000000))["data"]}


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
        self.backup = prefs.get("backup") is True
        self.prefer = {m: g for m, g in DEFAULTS.items()}
        for model in MODELS:
            g = prefs.get(model)
            if g in GROUPS and model in KNOWN[g]:
                self.prefer[model] = g

    def _slot(self, slot):
        return self.vault(dict(action="nyx_read", slot=slot))

    def _state(self, slot):
        return self.vault(dict(action="nyx_status", slot=slot))

    def _options(self, model):
        if model not in MODELS:
            raise ValueError("Неизвестная модель")
        order = sorted(GROUPS, key=lambda g: g != self.prefer[model])
        groups = [g for g in order if self._state(g) != "empty"]
        if not groups and self._state("legacy") != "empty":
            return ["legacy"]
        return [g for g in groups if model in KNOWN[g]]

    def status(self):
        with self.lock:
            return dict(slots={g: self._state(g) for g in (*GROUPS, "legacy")},
                        prefer=self.prefer.copy(), backup=self.backup,
                        routes={m: self._options(m) for m in MODELS}, events=list(self.events))

    def for_model(self, model):
        with self.lock:
            opts = self._options(model)
            if not opts:
                raise ValueError("Нет ключа для этой модели. Откройте «Настройки → API и модели».")
            gen = self.generation
            opts = opts[:2 if self.backup else 1]

        def run(body):
            if body.get("model") != model:
                raise ValueError("Модель изменилась")
            for i, group in enumerate(opts):
                with self.lock:
                    if self.generation != gen:
                        raise ValueError("Настройки API изменились")
                    token = self._slot(group)
                    if not token:
                        raise ValueError("Нет ключа для модели")
                try:
                    data = self.send(token, body)
                except urllib.error.HTTPError as exc:
                    if i + 1 >= len(opts) or not rejected(exc):
                        self.log(model, group, str(exc.code), i)
                        raise
                    self.log(model, group, "reserve", i)
                    continue
                except Exception:
                    self.log(model, group, "error", i)
                    raise
                self.log(model, group, "ok", i)
                data["route"] = group
                return data
        return run

    def log(self, model, group, state, retry):
        with self.lock:
            self.events.insert(0, dict(model=model, group=group, state=state,
                                      retry=bool(retry), at=time.time()))
            del self.events[8:]

    def configure(self, q):
        with self.lock:
            pref = self.prefer.copy()
            if "model" in q:
                model, group = q["model"], q.get("group")
                if group not in GROUPS or model not in KNOWN[group]:
                    raise ValueError("Выберите доступную группу")
                pref[model] = group
            backup = q.get("backup", self.backup) is True
            self.path.parent.mkdir(exist_ok=True, parents=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(pref, backup=backup)), "utf8")
            tmp.replace(self.path)
            self.prefer, self.backup = pref, backup
            self.generation += 1
            return self.status()

    def verify(self, q):
        slot = q.get("slot")
        with self.lock:
            if slot not in (*GROUPS, "legacy"):
                raise ValueError("Укажите группу")
            key = q.get("key", "").strip() or self._slot(slot)
            if not re.fullmatch(r"[!-~]{12,512}", key) or "://" in key:
                raise ValueError("Проверьте формат ключа")
            gen = self.generation
        ids = self.probe(key)
        v2, v3 = GLM54 in ids, GLM in ids
        if v2 == v3:
            raise ValueError("Не удалось однозначно определить группу по каталогу Nyxos. Ключ не изменён.")
        group = "v2" if v2 else "v3"
        if group != slot and slot != "legacy":
            raise ValueError("Этот ключ относится к AUTO-" + group.upper() + ". Используйте соответствующую карточку.")
        with self.lock:
            if gen != self.generation:
                raise ValueError("Настройки изменились. Проверьте группу снова.")
            if slot == "legacy" and self._state(group) != "empty":
                raise ValueError("Для этой группы уже есть ключ. Замена доступна в её карточке.")
            if any(self._slot(g) == key for g in GROUPS if g != group):
                raise ValueError("Этот ключ уже используется в другой группе")
            if slot == "legacy" or q.get("key") or q.get("persist"):
                save = self._state(slot) == "saved" if slot == "legacy" else q.get("save", True)
                self.vault(dict(action="nyx_save" if save else "nyx_session", slot=group, key=key))
                self.generation += 1
                if slot == "legacy":
                    self.vault(dict(action="nyx_delete", slot=slot))
            return dict(group=group, count=len(ids), models=[m for m in MODELS if m in ids])

    def plan(self, body):
        model = body.get("model")
        if body.get("max_tokens") != 1350 or len(json.dumps(body,ensure_ascii=False)) > 95000:
            raise ValueError("Проверьте параметры планировщика")
        # A user-supplied active key in the task is never submitted to a provider.
        payload = json.dumps(body, ensure_ascii=False)
        with self.lock:
            for group in (*GROUPS, "legacy"):
                if self._state(group) != "empty":
                    token = self._slot(group)
                    if token and token in payload:
                        raise ValueError("Уберите ключ из текста задания")
        result = self.for_model(model)(body)
        return {k: result.get(k) for k in ("content", "usage", "route", "stop_reason")}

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
            if op not in ("verify", "plan"):
                raise ValueError("Неизвестное действие")
            now = time.monotonic()
            self.jobs = {k: v for k, v in self.jobs.items() if now-v["at"] < 180}
            if any(j.get("busy") and j["op"] == op for j in self.jobs.values()):
                raise ValueError("Дождитесь предыдущего запроса")
            ticket = secrets.token_hex(12)
            self.jobs[ticket] = dict(at=now, busy=True, op=op)
        def worker():
            try:
                data = self.verify(q) if op == "verify" else self.plan(q["body"])
                result = dict(data=data)
            except Exception as exc:
                reason = provider_error(exc) or ("Проверьте подключение к Nyxos." if op == "verify"
                    else "Не удалось получить план. Списание возможно. Проверьте историю API.")
                if type(exc) is ValueError and str(exc).startswith(("Этот ключ","Для этой","Не удалось однозначно","Настройки изменились","Проверьте формат","Нет ключа","Уберите ключ")):
                    reason = str(exc)
                result = dict(error=reason)
            with self.lock:
                self.jobs[ticket] = dict(at=now, **result)
        threading.Thread(target=worker,daemon=True).start()
        return dict(ticket=ticket)

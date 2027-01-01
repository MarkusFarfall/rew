"""Studio's private pipe. Only the original Bridge API is exposed to the tunnel."""

import sys, os, subprocess, threading, time, json, shutil, secrets
import urllib.request, re, zipfile, base64, io, ctypes
from pathlib import Path


import studio_storage, studio_updates, studio_rollback, agent_alerts, history_recovery
alerts=agent_alerts.Monitor()
def _plain_path(p):
    return Path(re.sub(r"^\\\\\?\\", "", str(Path(p).resolve())))
DEFAULT = _plain_path(os.environ["STUDIO_DATA"])
POINTER = DEFAULT.parent/"workspace.path"
ROOT = DEFAULT
HOME = _plain_path(Path(os.environ["STUDIO_AGENT"]).resolve().parents[2])
WEB_PREVIEW=(HOME/"web-preview.flag").is_file()
# Prefer a per-user directory beside a fresh, writable per-user install on another disk.
if (not POINTER.exists() and not DEFAULT.exists() and not (HOME/"portable.flag").exists()
    and not os.getenv("STUDIO_ISOLATED") and HOME.drive.lower()!=DEFAULT.drive.lower()):
    import getpass
    custom=HOME.parent/("Bridge Studio Web Preview Data" if WEB_PREVIEW else "Bridge Studio Data")/getpass.getuser()/"Workspace"
    if not custom.exists() and custom.resolve()==custom.absolute():
        try:
            custom.mkdir(parents=True)
            POINTER.parent.mkdir(parents=True,exist_ok=True)
            pending=POINTER.with_suffix(".tmp-"+secrets.token_hex(4))
            pending.write_text(str(custom),encoding="utf8")
            pending.replace(POINTER)
        except OSError:
            pass
storage_error = ""
if POINTER.is_file():
    try:
        selected=Path(POINTER.read_text("utf8").strip())
        if not selected.is_absolute() or not selected.is_dir() or selected.resolve()!=selected.absolute():
            raise ValueError()
        ROOT=selected.resolve()
    except (ValueError,OSError):
        storage_error="Выбранный диск недоступен. Подключите его и перезапустите Studio или вернитесь к исходной папке."
ROOT.mkdir(exist_ok=True, parents=True)
if not storage_error:
    studio_storage.runtime(ROOT)

CONFIG = Path(
    os.environ.get("STUDIO_CONFIG", DEFAULT.parent/"WebPreviewConfig" if WEB_PREVIEW else Path(os.environ["APPDATA"]) / "BridgeStudio")
)
os.environ.update(MCP_BRIDGE_HOME=str(CONFIG), MCP_BRIDGE_NO_CLIPBOARD="1")
import bridge_proxy as b
import mcp, exchange, work, trace_feed, render_jobs

if "--host" not in sys.argv:
    os.environ["STUDIO_PROBE"] = secrets.token_hex(16)
    original_get = mcp.http_get

    def probe_get(url, token, extra=None, timeout=200):
        return original_get(
            url,
            token,
            {**(extra or {}), "X-Studio-Probe": os.environ["STUDIO_PROBE"]},
            timeout,
        )

    mcp.http_get = probe_get

b.HERE = ROOT
b.EXCHANGE = ROOT / "exchange"
b.LOGS_DIR = ROOT / "logs"
b.LOGS_DIR.mkdir(exist_ok=True)
DB = ROOT / "projects.sqlite3"
alerts.database=DB
exchange.prepare(b.EXCHANGE)
if not storage_error: (ROOT/"Projects").mkdir(exist_ok=True)
AGENT = Path(os.environ["STUDIO_AGENT"])
updates=studio_updates.Updates(HOME,ROOT,os.environ.get("STUDIO_APP_EXE",""))
OLD = Path(os.environ["APPDATA"]) / "mcp-bridge"
FOLDERS = ("", *exchange.FOLDERS)
settings = CONFIG / "studio.json"
if not storage_error and "--host" not in sys.argv and DB.is_file():
    history_recovery.remember(CONFIG,ROOT)
state = {"events": [], "editors": {}, "checking": False, "address": "", "started": 0}
child = None
legacy = False
cfg = {}
generation = 0


def emit(kind):
    state["events"] = [dict(text=kind, at=int(time.time()))] + state["events"][:39]


def own_process_tree():
    # Windows x64 JOBOBJECT_EXTENDED_LIMIT_INFORMATION. Only our host and
    # its descendants join the job. Existing editors and servers stay outside.
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    ptr = ctypes.c_void_p
    kernel.CreateJobObjectW.restype = ptr
    kernel.SetInformationJobObject.argtypes = [ptr, ctypes.c_int, ptr, ctypes.c_ulong]
    kernel.AssignProcessToJobObject.argtypes = [ptr, ptr]
    job = kernel.CreateJobObjectW(None, None)
    info = ctypes.create_string_buffer(144)
    ctypes.c_uint32.from_buffer(info, 16).value = 0x2000
    if (
        not job
        or not kernel.SetInformationJobObject(job, 9, info, 144)
        or not kernel.AssignProcessToJobObject(job, -1)
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    # Keep the handle open until process exit.
    return job


def host():
    own_process_tree()
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

    # Keep the host independent of the GUI's working directory and console.
    def close_on_eof():
        sys.stdin.buffer.readline()
        b.STOPPING.set()

    threading.Thread(target=close_on_eof, daemon=True).start()
    sys.argv = ["bridge_proxy.py"]
    agent_alerts.observe_host(b,work)
    b.BridgeHandler.observer = trace_feed
    b.main()


def get(url, token=""):
    req = urllib.request.Request(
        url, headers={"Authorization": "Bearer " + token} if token else {}
    )
    with urllib.request.build_opener(
        mcp.NoRedirect(), urllib.request.ProxyHandler({})
    ).open(req, timeout=1.5) as r:
        return json.loads(r.read(16384))


def base():
    return "http://127.0.0.1:" + str(cfg["proxy_port"])


def connected():
    try:
        return get(base() + "/ping", cfg["token"]).get("ok") is True
    except Exception:
        return False


def active():
    return legacy or child is not None and child.poll() is None


def line(web=False):
    url = state["address"]
    if not url or not active() or not connected():
        raise ValueError("Подключение ещё не готово. Обновите статус.")
    if web:
        import hashlib
        payload=url.rstrip("/")+" "+cfg["token"]
        value="MCP-WEB-V1 "+payload+" "+hashlib.sha256(payload.encode()).hexdigest()[:12]
        mcp.parse_connection(value)
        return value
    return "MCP-CONNECT " + url + "#" + cfg["token"]


def legacy_address():
    try:
        addr, token = mcp.parse_connection(
            (OLD / "CONNECT.txt").read_text(encoding="utf-8-sig")
        )
        if token == cfg["token"] and addr.startswith(("https://", base())):
            return addr
    except OSError:
        pass
    return ""


def refresh():
    if state["checking"] or not active():
        return
    state["checking"] = True
    epoch = generation
    address, token = base(), cfg["token"]

    def probe(name):
        class Probe(mcp.MCPClient):
            def _save_session(self, sid):
                self.session_id = sid

        start = time.monotonic()
        result = dict(status="offline", count=0)
        try:
            client = Probe(address, token, name)
            client.ready = False
            tools = client.list_all("tools")
            result.update(status="plugin", count=len(tools))
            tool, args = (
                ("get_scene_info", {})
                if name == "blender"
                else ("manage_scene", {"action": "get_active"})
            )
            if name=="babylon":tool,args="get_active_scene",{}
            res = client.rpc("tools/call", {"name": tool, "arguments": args})
            data = res.get("structuredContent") or {}
            if not res.get("isError") and data.get("success") is not False:
                if name=="babylon":
                    scene=json.loads(res["content"][0]["text"])
                    result.update(scene=scene["path"],meshes=scene["meshCount"],connector=scene.get("studioConnector",False),saveRequest=scene.get("saveRequest"))
                elif name == "unity":
                    if not (data.get("data") or {}).get("isLoaded"):
                        raise ValueError()
                elif not re.search(
                    r"\bScene\b", str(data.get("result") or res.get("content"))
                ):
                    raise ValueError()
                result.update(
                    status="ready", ms=round(1000 * (time.monotonic() - start))
                )
        except Exception:
            pass
        if epoch == generation:
            state["editors"][name] = result

    def run():
        threads = [
            threading.Thread(target=probe, args=(n,), daemon=True) for n in (("blender","unity","babylon") if cfg.get("babylon_mode") in ("read","edit") else ("blender","unity"))
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(45 if cfg.get("babylon_mode") in ("read","edit") else 12)
        if epoch == generation:
            state["checking"] = False
            emit("Проверка редакторов завершена")

    threading.Thread(target=run, daemon=True).start()


def watch(proc, epoch):
    for raw in proc.stdout:
        if epoch != generation:
            return
        text = raw.decode("utf8", "replace").strip()
        if text.startswith("STUDIO_SIGNAL "):
            try:
                op,task,run=json.loads(text.split(" ",1)[1])
                alerts.signal(op,task,run)
            except (TypeError,ValueError):
                continue
        elif text.startswith("STUDIO_TRACE "):
            trace_feed.accept(text[13:])
        elif text.endswith("] Waiting for public tunnel health"):
            state["tunnelPending"] = True
        elif text.endswith("] Public tunnel verified"):
            state["tunnelPending"] = False
        elif text.startswith("MCP-CONNECT "):
            addr, token = mcp.parse_connection(text)
            if token == cfg["token"]:
                state.update(address=addr, tunnelPending=bool(b.TUNNELS["cloudflared"][0].fullmatch(addr)))
                emit("Адрес подключения получен")
                refresh()
        elif "Tunnel stopped" in text:
            state["address"] = ""
            emit("Восстановление туннеля")
        elif "reconnected with the same" in text:
            state["address"] = b.CONNECT_PATH.read_text().split("#")[0].split()[-1]
        elif "Downloading the official" in text:
            emit("Загрузка Cloudflare")
        elif "uvx not found" in text:
            emit("Для запуска серверов установите uv")
        elif "PORT CONFLICT" in text:
            emit("Конфликт портов редакторов")
        elif "not installed" in text or "Download failed" in text:
            emit("Туннель недоступен. Проверьте установку провайдера")
        elif "/mcp" in text and "->" in text and not state["checking"]:
            match = re.search(
                r"(blender|unity)\s+\w+\s+->\s+(\d+)\s+\((\d+) ms\)", text
            )
            if match:
                name, code, ms = match.groups()
                emit(f"{name.title()} · HTTP {code} · {ms} мс")
    if generation == epoch:
        state["address"] = ""
        alerts.signal("lost")
        emit("Мост завершил работу. Проверьте порты и настройки")


def options():
    return {
        "port": 8787,
        "tunnel": "cloudflared",
        "auto": True,
        "babylon_mode":"off", "babylon_port":0,"babylon_restore":False,
        "blender": 8000,
        "unity": 8080,
        **b.read_json(settings),
    }


def start():
    global cfg, child, generation
    if active():
        return
    opts = options()
    if b.port_open("127.0.0.1", opts["port"]):
        raise ValueError(
            "Порт занят. Закройте старый мост или измените порт в настройках."
        )
    cfg = dict(
        b.DEFAULT_CONFIG,
        token=secrets.token_urlsafe(24),
        proxy_port=opts["port"],
        tunnel=opts["tunnel"],
        auto_start_backends=opts["auto"],
        babylon_mode=opts["babylon_mode"], babylon_port=opts["babylon_port"],
        babylon_project=opts.get("babylon_project",""),
        babylon_restore=opts.get("babylon_restore") is True,
    )
    for editor in ("unity","blender"):
        cfg[editor + "_url"] = "http://127.0.0.1:" + str(opts[editor])
    alerts.reset()
    b.save_config(cfg)
    generation += 1
    state.update(address="", tunnelPending=False, started=int(time.time()), editors={}, checking=False)
    argv = (
        [sys.executable]
        + ([] if getattr(sys, "frozen", False) else [__file__])
        + ["--host"]
    )
    child = subprocess.Popen(
        argv,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        creationflags=b.NO_WINDOW,
        env=dict(os.environ, PYTHONUTF8="1"),
    )
    threading.Thread(target=watch, args=(child, generation), daemon=True).start()
    emit("Запуск моста")


def stop():
    global generation, child
    if legacy:
        raise ValueError("Этот мост запущен отдельно. Закройте его окно.")
    generation += 1
    alerts.reset()
    if child and child.poll() is None:
        child.stdin.close()
        try:
            child.wait(timeout=4)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
    child = None
    state.update(address="", tunnelPending=False, started=0, editors={}, checking=False)
    emit("Мост остановлен")


def journal(op, name=None, rev=None):
    if legacy:
        if not str(state.get("version", "")).startswith(("7.","8.","9.","10.","11.","12.")):
            raise ValueError(
                "Для журнала проектов нужен мост 7.0. Закройте старое окно моста и нажмите «Запустить мост»."
            )
        return work.request(
            base(), cfg["token"], dict(op=op, id=name, rev=rev), mcp.NoRedirect
        )
    if not DB.exists():
        return []
    # Journal initialization is reserved for host startup; it marks interrupted jobs.
    store = object.__new__(work.Journal)
    store.path = DB
    return store.dispatch(dict(op=op, id=name, rev=rev))


def shared():
    if not legacy:
        return b.EXCHANGE
    if not str(state.get("version", "")).startswith(("7.","8.","9.","10.","11.","12.")):
        raise ValueError("Для обмена файлами запустите мост из Bridge Studio")
    path = Path(journal("folder"))
    if (
        not path.is_absolute()
        or path.name != "exchange"
        or not path.is_dir()
        or path.is_symlink()
    ):
        raise ValueError("Папка внешнего моста недоступна")
    return path


def folder(name):
    if name not in FOLDERS:
        raise ValueError("Недопустимая папка")
    root = shared()
    dest = root / name
    if dest.resolve() != dest.absolute() or not dest.is_dir():
        raise ValueError("Папка недоступна")
    return dest


def listing():
    root = shared()
    return exchange.studio_files(root)


def preview(q):
    from PIL import Image, ImageOps

    name = q["name"]
    group=q["group"]
    f = exchange.exchange_path(shared(), group+"/"+name if group else name)
    if f.is_symlink() or not f.is_file() or f.resolve()!=f.absolute() or f.stat().st_nlink != 1:
        raise ValueError("Ссылка недоступна")
    if f.suffix.lower() in (".glb", ".gltf", ".mp4", ".webm"):
        if f.stat().st_size > 16 * 1024**2:
            raise ValueError(
                "Для предпросмотра модели или видео нужно до 16 МиБ. Откройте папку в проводнике."
            )
        data = base64.b64encode(f.read_bytes()).decode()
        if f.suffix.lower() in (".glb", ".gltf"):
            return dict(model=data)
        return dict(video="data:video/" + f.suffix[1:].lower() + ";base64," + data)
    if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"):
        with Image.open(f) as im:
            if im.width * im.height > 40000000:
                raise ValueError("Слишком большое изображение")
            im.thumbnail((110, 100) if q.get('thumb') else (360, 260) if q.get('card') else (1000,700))
            buf = io.BytesIO()
            ImageOps.exif_transpose(im).convert("RGBA").save(buf, "PNG")
            return dict(
                image="data:image/png;base64,"
                + base64.b64encode(buf.getvalue()).decode()
            )
    if f.suffix.lower() in (
        ".txt",
        ".md",
        ".cs",
        ".json",
        ".py",
        ".log",
        ".xml",
        ".csv",
        ".shader",
        ".yaml",
        ".obj",
    ):
        with f.open("rb") as stream:
            return dict(text=stream.read(65536).decode("utf-8-sig", "replace"))
    raise ValueError("Для этого формата откройте папку в проводнике")


def import_files(q):
    dest = folder(q["group"])
    paths = [Path(f) for f in q["paths"]]
    if not 1 <= len(paths) <= 100:
        raise ValueError("До 100 файлов за раз")
    names=[]
    for f in paths:
        name=f.name
        if q.get("unique"):
            stem=re.sub(r"[^\w .()-]","_",f.stem)[:115]
            name=(stem if re.match(r"[\w-]",stem) else "file-"+stem)+f.suffix
            if (dest/name).exists() or name.casefold() in {v.casefold() for v in names}:
                name=Path(name).stem+"-"+secrets.token_hex(4)+f.suffix
        names.append(name)
        if (
            not exchange.valid(name)
            or not f.is_file()
            or f.is_symlink()
            or (dest / name).exists()
        ):
            raise ValueError("Проверьте имя и убедитесь, что файла ещё нет в папке")
        if f.stat().st_size > exchange.LIMIT:
            raise ValueError("Максимум 8 ГиБ на файл")

    errors=[]
    def copy():
        for f,name in zip(paths,names):
            tmp = dest / (secrets.token_hex(12) + ".partial~")
            try:
                with f.open("rb") as src, tmp.open("xb") as out:
                    shutil.copyfileobj(src, out, 1024 * 1024)
                tmp.rename(dest / name)
                emit("Файл добавлен в обменник")
            except OSError:
                errors.append(name)
                emit("Не удалось скопировать файл")
            finally:
                tmp.unlink(missing_ok=True)

    if q.get("sync"):
        copy()
        if errors:
            raise ValueError("Не удалось скопировать файл: " + ", ".join(errors))
    else:
        threading.Thread(target=copy, daemon=True).start()
    if q.get("unique") or q.get("sync"):
        grp = q["group"]
        return [f"{grp}/{name}" if grp else name for name in names]


def import_bytes(q):
    import binascii
    grp = q.get("group", "references")
    dest = folder(grp)
    raw_name = str(q.get("name") or "clipboard.png")
    p = Path(raw_name)
    ext = p.suffix.lower() or ".png"
    if ext not in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp") and not exchange.valid("file" + ext):
        raise ValueError("Неподдерживаемый формат файла")
    stem = re.sub(r"[^\w .()-]", "_", p.stem)[:100]
    base_name = stem if re.match(r"[\w-]", stem) else "clip-" + stem
    name = f"{base_name}-{secrets.token_hex(4)}{ext}"
    if not exchange.valid(name):
        raise ValueError("Недопустимое имя файла")
    raw_b64 = q.get("data", "")
    if not isinstance(raw_b64, str) or not raw_b64:
        raise ValueError("Пустой файл")
    if "," in raw_b64 and raw_b64.startswith("data:"):
        raw_b64 = raw_b64.split(",", 1)[1]
    try:
        payload = base64.b64decode(raw_b64, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("Некорректные данные файла")
    if not payload or len(payload) > 20 * 1024 * 1024:
        raise ValueError("Максимум 20 МиБ на вставленное изображение")
    tmp = dest / (secrets.token_hex(12) + ".partial~")
    try:
        with tmp.open("xb") as out:
            out.write(payload)
        tmp.rename(dest / name)
        emit("Файл добавлен в обменник")
    finally:
        tmp.unlink(missing_ok=True)
    return f"{grp}/{name}" if grp else name


def delete_project(project_id):
    import sqlite3
    from contextlib import closing
    if legacy or not DB.exists():
        raise ValueError("Удаление доступно только на собственном мосте Studio")
    if not isinstance(project_id, str) or not project_id.strip():
        raise ValueError("Не указана работа")
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        exists = db.execute("SELECT 1 FROM revisions WHERE project=? LIMIT 1", (project_id,)).fetchone()
        if not exists:
            raise ValueError("Работа не найдена")
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if {"babylon_events","receipts","runs"}<=tables:
            db.execute("DELETE FROM babylon_events WHERE receipt IN (SELECT id FROM receipts WHERE run IN (SELECT id FROM runs WHERE task=?))",(project_id,))
        if "diagnostics" in tables and "receipts" in tables and "runs" in tables:
            db.execute(
                "DELETE FROM diagnostics WHERE receipt IN (SELECT id FROM receipts WHERE run IN (SELECT id FROM runs WHERE task=?))",
                (project_id,),
            )
        if "receipts" in tables and "runs" in tables:
            if "studio_events" in tables:
                db.execute("DELETE FROM studio_events WHERE receipt IN (SELECT id FROM receipts WHERE run IN (SELECT id FROM runs WHERE task=?))",(project_id,))
            if "technical_receipts" in tables:
                db.execute("DELETE FROM technical_receipts WHERE receipt IN (SELECT id FROM receipts WHERE run IN (SELECT id FROM runs WHERE task=?))",(project_id,))
            db.execute("DELETE FROM receipts WHERE run IN (SELECT id FROM runs WHERE task=?)", (project_id,))
        if "runs" in tables:
            db.execute("DELETE FROM runs WHERE task=?", (project_id,))
        if "messages" in tables:
            db.execute("DELETE FROM messages WHERE task=?", (project_id,))
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='studio_titles'").fetchone():
            db.execute("DELETE FROM studio_titles WHERE project=?", (project_id,))
        db.execute("DELETE FROM revisions WHERE project=?", (project_id,))
        if "job_tasks" in tables and "jobs" in tables:
            db.execute("DELETE FROM jobs WHERE id IN (SELECT id FROM job_tasks WHERE task=?)",(project_id,))
        for tbl in ("review_tips","review_windows","review_signals","editor_bindings","job_tasks","file_observations", "task_renders", "companion", "analyses", "critic_settings", "critiques", "critic_remarks", "critic_frames"):
            if tbl in tables:
                db.execute(f"DELETE FROM {tbl} WHERE task=?", (project_id,))
    with alerts.lock:
        alerts.runs.pop(project_id, None)
    return True


session_keys={}
def nyx_key(q):
    slot=q.get("slot","legacy")
    if slot not in ("v2","v3","legacy"):raise ValueError("Неизвестная группа")
    path = CONFIG / ("nyxos.dpapi" if slot=="legacy" else "nyxos-"+slot+".dpapi")
    if q["action"]=="nyx_status":
        return "session" if slot in session_keys else "saved" if path.is_file() else "empty"
    if q["action"]=="nyx_session":
        if not re.fullmatch(r"[!-~]{12,512}",q["key"]):raise ValueError("Проверьте ключ")
        session_keys[slot]=q["key"]
        return
    if q["action"]=="nyx_read" and slot in session_keys:return session_keys[slot]
    # Private Studio IPC only. Never include this in Workspace, status or exports.
    if q["action"] == "nyx_delete":
        session_keys.pop(slot,None)
        path.unlink(missing_ok=True)
        return
    save = q["action"] == "nyx_save"
    if not save and not path.exists():
        return ""
    if save and not re.fullmatch(r"[!-~]{12,512}", q["key"]):
        raise ValueError("Проверьте ключ Nyxos")
    raw = q["key"].encode() if save else path.read_bytes()

    class Blob(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("ptr", ctypes.c_void_p)]

    buffer = ctypes.create_string_buffer(raw)
    src = Blob(len(raw), ctypes.addressof(buffer))
    dst = Blob()
    lib = ctypes.windll.crypt32
    fn = lib.CryptProtectData if save else lib.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):
        raise ValueError("Windows не смогла обработать ключ Nyxos")
    try:
        data = ctypes.string_at(dst.ptr, dst.size)
        if not save:
            return data.decode("ascii")
        CONFIG.mkdir(exist_ok=True, parents=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)
        session_keys.pop(slot,None)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dst.ptr))


from companion import Companion
from api_routes import Routes
from executor import Executor
routes=Routes(CONFIG,nyx_key)
executor=Executor(ROOT,routes,reader=lambda editor:command(dict(action="snapshot",editors=[editor])))
assistant=Companion(DB,routes,lambda:command({"action":"skills"}))
assistant.activity=alerts.status

import signal_design
designer=signal_design.Designer(CONFIG/"signals.json",agent_alerts.TONES,assistant.key)

def command(q):
    global legacy, generation
    action = q["action"]
    if action=="nyx_api":
        result=routes.handle(q)
        if q.get("op")!="delete" or any(result["routes"].values()) or storage_error:
            return result
        action="nyx_delete"
    if storage_error and action not in ("status","storage","find_history","relocate","updates","open","nyx_read","skills","activity","alerts"):
        raise ValueError(storage_error)
    if action=="executor":
        if legacy and (q.get("project") or q.get("editor") or q.get("op")=="share"):
            raise ValueError("Используйте собственный мост Studio")
        return executor.handle(q)
    if action in ("upgrade","relocate") and executor.busy():
        raise ValueError("Приостановите исполнителя и дождитесь завершения шага")
    if action=="web":
        import web_project
        return web_project.local(ROOT,q)
    if action=="babylon_configure":
        import babylon_install
        return babylon_install.configure(ROOT,q["path"],q.get("remove") is True)
    if action=="signals":return designer.handle(q)
    if action=="nyx_delete" and q.get("action")=="nyx_api":
        assistant.disable_auto()
        if DB.exists():
            import critic
            with critic.connection(DB) as db:
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='critic_settings'").fetchone():
                    for row in db.execute("SELECT task,prefs FROM critic_settings").fetchall():
                        prefs=json.loads(row["prefs"])
                        prefs["mode"]="off"
                        db.execute("UPDATE critic_settings SET prefs=? WHERE task=?",(json.dumps(prefs),row["task"]))
        return result
    import services
    if action=="critic":
        import critic
        if q.get("op") == "applyDefaults":
            if legacy:
                raise ValueError("Для настройки критика нужен встроенный мост")
            return critic.apply_defaults(DB,q["options"],routes.status()["routes"],q.get("include"))
        if legacy or not DB.exists():raise ValueError("Нужна история Studio")
        return critic.panel(DB,q)
    if action=="companion":
        if legacy or not DB.exists() or storage_error:raise ValueError("Нужна история на собственном мосте Studio")
        return assistant.handle(q)
    if action=="continuation":
        if legacy:
            return journal("load",q["id"])
        if storage_error or not DB.exists():
            raise ValueError("История Studio недоступна")
        import continuation
        return continuation.snapshot(DB,q["id"])
    if action=="quality_memory":
        import quality_memory
        return quality_memory.report(DB,q.get("id"))
    if action=="snapshot":
        if not active():raise ValueError("Сначала запустите мост")
        return services.read_context(mcp,base(),cfg["token"],q["editors"])
    if action=="activity":
        return [] if legacy else services.activity(DB)
    if action=="alerts":
        alerts.configure(q)
        return True
    if action=="tone_preview":
        if q["tone"] not in agent_alerts.TONES:raise ValueError("Неизвестный сигнал")
        alerts.outbox.put_nowait((dict(kind="preview",tone=q["tone"]),time.monotonic()))
        return True
    if action=="alarm_ack":
        with alerts.lock:
            if alerts.target and alerts.target["id"]==q.get("id"):
                alerts.target=None
        return True
    if action=="alarm_test":
        alerts.add("test",hint="Так выглядит уведомление. Наведите курсор, чтобы задержать окно.")
        return True
    if action=="alarm_mute":
        alerts.muted=time.monotonic()+(1800 if q.get("mute") else 0)
        return True
    if action=="release_page":
        return os.startfile("https://github.com/MarkusFarfall/rew/releases/latest")
    if action=="updates" and WEB_PREVIEW:return dict(updates.status(),state="preview")
    if action=="upgrade" and WEB_PREVIEW:raise ValueError("В Web Preview общий канал обновлений отключён")
    if action=="updates":
        if q.get("mode") in ("check","download"):
            updates.begin(q["mode"])
        return dict(updates.status(),rollback=studio_rollback.VERSION)
    if action=="upgrade":
        if active() or legacy or storage_error:raise ValueError("Остановите мост и проверьте доступность папки данных")
        if q.get("rollback") is not None:
            if q["rollback"]!=studio_rollback.VERSION or q.get("confirm") is not True:
                raise ValueError("Подтвердите откат на проверенную версию")
            if updates.status()["state"]=="downloading":
                raise ValueError("Дождитесь завершения загрузки")
            import web_project
            with web_project.LOCK:
                if None in web_project.DESKTOP_JOBS.values():
                    raise ValueError("Дождитесь завершения операции Web")
            if (POINTER.exists() and Path(POINTER.read_text("utf8").strip())!=ROOT) or (not POINTER.exists() and DEFAULT!=ROOT):
                raise ValueError("Рабочая папка изменилась. Перезапустите Studio.")
            return studio_rollback.launch(HOME,ROOT,updates.portable,os.environ.get("STUDIO_APP_EXE",""),history_recovery,services)
        if updates.status()["state"]!="ready":
            raise ValueError("Сначала скачайте обновление")
        try:
            history_recovery.snapshot(ROOT)
            history_recovery.remember(CONFIG,ROOT)
        except Exception as exc:
            raise ValueError("Не удалось сделать резервную копию истории. Проверьте базу и свободное место рядом с Workspace.") from exc
        target=updates.install()
        services.launch_update(target,HOME,portable=updates.portable,digest=updates.status()["digest"])
        return str(target)
    if action=="find_history":
        return history_recovery.discover(ROOT,DEFAULT,HOME,CONFIG,q.get("parent"))
    if action=="storage":
        return dict(path=str(ROOT),free=shutil.disk_usage(ROOT).free,warning=storage_error)
    if action=="storage_plan" or action=="relocate":
        if active() or legacy: raise ValueError("Сначала остановите мост")
        if updates.status()["state"]=="downloading":raise ValueError("Дождитесь загрузки обновления")
        if action=="relocate" and q.get("reopen"):
            return history_recovery.switch(ROOT,DEFAULT,CONFIG,q["reopen"])
        if updates.status()["state"]=="ready":raise ValueError("Сначала завершите обновление")
        if storage_error:
            if action=="relocate" and q.get("reset") is True:
                POINTER.rename(POINTER.with_suffix(".old-"+secrets.token_hex(4)))
                return True
            raise ValueError(storage_error)
        if action=="storage_plan":return studio_storage.plan(ROOT,q["parent"])
        return studio_storage.relocate(ROOT,q["parent"],POINTER)
    if action=="report":
        if legacy or not DB.exists():raise ValueError("Нет локального журнала")
        directory=ROOT/"logs"
        directory.mkdir(exist_ok=True)
        path=directory/("diagnostics-"+time.strftime("%Y%m%d-%H%M%S")+"-"+secrets.token_hex(3)+".json")
        with path.open("x",encoding="utf8") as file:
            json.dump(services.diagnostics(DB,q["id"],1000),file,indent=2)
        return str(path)
    if action == "dialog":
        import dialog
        if legacy or not DB.exists():
            raise ValueError("Диалог доступен на собственном мосте Studio 4")
        info=dialog.studio(DB,q)
        if q.get("decision")=="approve":
            with alerts.lock:alerts.runs.pop(q["id"],None)
        if q.get("decision")=="keep":
            alerts.signal("mark",q["id"])
        info["timeline"]=services.timeline(DB,q["id"])
        info["activityWindows"]=services.activity_windows(DB,q["id"])
        info["diagnostics"]=services.diagnostics(DB,q["id"])
        return info
    if action == "trace":
        return trace_feed.query(q)
    if action == "status":
        if legacy:
            if not connected():
                generation += 1
                legacy = False
                state.update(address="", editors={}, checking=False)
                emit("Внешний мост отключён")
            else:
                state["address"] = legacy_address()
        if not active() and state["editors"]:
            state.update(editors={}, checking=False, address="")
        return dict(
            **state,
            monitor=dict(alerts.status(),detached=trace_feed.detached() if active() else [],renders=render_jobs.recent(b.EXCHANGE,overview=True)),
            babylonMode=cfg.get("babylon_mode","off") if active() else "off",
            active=active(),
            legacy=legacy,
            options=options(),
            uv=bool(b.find_exe("uvx")),
            path=str(ROOT),storageError=storage_error,
            port=cfg.get("proxy_port") if active() else options()["port"],
        )
    if action == "start":
        return start()
    if action == "stop":
        return stop()
    if action == "restart":
        stop()
        return start()
    if action == "refresh":
        return refresh()
    if action == "task_preview":
        import task_review
        return task_review.apply_plan_review("", q["spec"])
    if action == "task":
        conn=line(bool(q["spec"].get("webProject")))
        if q["spec"].get("history"):
            if legacy and not str(state.get("version","")).startswith(("8.","9.","10.","11.","12.")):
                raise ValueError("Для истории запустите Bridge 8")
            prepared=work.request(base(),cfg["token"],dict(op="prepare",id=q["id"],spec=q["spec"]),mcp.NoRedirect)
            if q["spec"].get("webProject"):
                import web_project
                if legacy:raise ValueError("Web требует встроенный мост Studio")
                web_project.grant(ROOT,q["id"],q["web"],q["spec"])
            if not legacy and prepared.get("created") and q.get("criticDefaults"):
                import critic
                critic.initialize_task(DB,q["id"],q["criticDefaults"],routes.status()["routes"])
        import task_review
        prompt=task_review.apply_plan_review(q["text"],q["spec"])
        return clipboard(prompt.replace("{{BRIDGE_CONNECT}}",conn))
    if action == "copy":
        data = q.get("text", "")
        if q.get("connect", True):
            conn = line(bool(q.get("webTask")))
            data = data.replace("{{BRIDGE_CONNECT}}", conn) if data else conn
        if not data:
            raise ValueError("Нет текста")
        return clipboard(data)
    if action == "save":
        opts = q["options"]
        port=opts.get("babylon_port",0)
        if opts.get("babylon_mode","off") not in ("off","read","edit") or type(port)!=int or port and not 1024<=port<=65535:
            raise ValueError("Проверьте режим и порт Babylon")
        ports = [opts[p] for p in ("port", "blender", "unity")]
        if len(set(ports)) < 3 or not all(
            type(p) == int and 1024 <= p <= 65535 for p in ports
        ):
            raise ValueError("Укажите три разных порта от 1024 до 65535")
        if opts["tunnel"] not in (*b.TUNNELS, "none"):
            raise ValueError("Неизвестный туннель")
        CONFIG.mkdir(exist_ok=True, parents=True)
        settings.write_text(json.dumps(opts), encoding="utf8")
        return
    if action=="rename_work":
        if legacy or storage_error or not DB.exists():
            raise ValueError("Откройте рабочую папку Studio")
        import project_titles
        return project_titles.rename(DB,q["id"],q["title"])
    if action=="projects" and not legacy and DB.exists():
        import project_titles
        return project_titles.apply(DB,journal("projects"))
    if action in ("projects", "jobs", "history", "load", "result", "summary"):
        return journal(action, q.get("id"), q.get("rev"))
    if action == "files":
        return listing()
    if action == "review":
        import frame_review
        return frame_review.review(shared(),q["names"])
    if action == "preview":
        return preview(q)
    if action == "import":
        return import_files(q)
    if action == "import_bytes":
        return import_bytes(q)
    if action == "delete_project":
        return delete_project(q.get("id"))
    if action in ("project_files","reveal_output"):
        import project_files
        if action=="reveal_output":
            return project_files.reveal(q["path"])
        return project_files.lookup(q,ROOT)
    if action=="output_task":
        import output_policy
        return output_policy.outputs(ROOT,q["id"],q.get("prepare") is True)
    if action in ("output_status","output_save","open_projects"):
        import output_policy
        if action=="output_save":
            if legacy: raise ValueError("Настройте расположение в Studio, которая запустила мост")
            return output_policy.save(ROOT,q["mode"],q.get("custom"))
        prefs=output_policy.status(ROOT)
        if action=="output_status": return prefs
        if prefs.get("error"): raise ValueError(prefs["error"])
        return os.startfile(prefs["base"])
    if action == "open":
        group = q["group"]
        os.startfile(
            str(
                ROOT
                if group == "data"
                else AGENT.parent
                if group == "agent"
                else folder(group)
            )
        )
        return
    if action == "skills":
        with zipfile.ZipFile(AGENT) as z:
            return [n.split("/")[-2] for n in z.namelist() if n.endswith("/SKILL.md")]
    if action == "skill":
        with zipfile.ZipFile(AGENT) as z:
            n = next(
                n for n in z.namelist() if n.endswith("/" + q["name"] + "/SKILL.md")
            )
            return z.read(n).decode("utf8", "replace")
    raise ValueError("Неизвестная команда")


def clipboard(text):
    # Unicode clipboard without shell, process arguments or temporary files.
    from ctypes import wintypes as w

    kernel, user = ctypes.WinDLL("kernel32"), ctypes.WinDLL("user32")
    kernel.GlobalAlloc.restype = kernel.GlobalLock.restype = w.HANDLE
    kernel.GlobalLock.argtypes = kernel.GlobalUnlock.argtypes = (
        kernel.GlobalFree.argtypes
    ) = [w.HANDLE]
    user.SetClipboardData.argtypes = [w.UINT, w.HANDLE]
    user.SetClipboardData.restype = w.HANDLE
    data = (text + "\0").encode("utf-16-le")
    user.OpenClipboard.argtypes = [w.HWND]
    if not user.OpenClipboard(int(os.environ.get("STUDIO_WINDOW", "0"))):
        raise ValueError("Буфер обмена занят")
    handle = None
    try:
        handle = kernel.GlobalAlloc(2, len(data))
        if not handle:
            raise OSError()
        ptr = kernel.GlobalLock(handle)
        if not ptr:
            raise OSError()
        ctypes.memmove(ptr, data, len(data))
        kernel.GlobalUnlock(handle)
        if not user.EmptyClipboard() or not user.SetClipboardData(13, handle):
            raise OSError()
        handle = None
    finally:
        if handle:
            kernel.GlobalFree(handle)
        user.CloseClipboard()


def main():
    global cfg, legacy
    old = b.read_json(OLD / "bridge.config.json")
    if (
        old.get("token")
        and type(old.get("proxy_port")) == int
        and not os.getenv("STUDIO_ISOLATED")
    ):
        cfg = old
        if b.port_open("127.0.0.1", cfg["proxy_port"]) and connected():
            legacy = True
            state.update(
                address=legacy_address(), version=get(base() + "/health").get("version")
            )
            emit("Найден запущенный мост")
            refresh()
    if not legacy and not storage_error:
        import critic
        import observations
        import web_environment
        threading.Thread(target=web_environment.monitor,args=(DB,),daemon=True).start()
        threading.Thread(target=observations.monitor,args=(DB, ROOT),daemon=True).start()
        threading.Thread(target=critic.monitor,args=(DB,ROOT,assistant.key,alerts.add),daemon=True).start()
        threading.Thread(target=assistant.monitor,daemon=True).start()
    try:
        for raw in sys.stdin.buffer:
            try:
                reply = {"value": command(json.loads(raw))}
            except ValueError as exc:
                reply = {"error": str(exc)[:180]}
            except Exception as exc:
                reply = {"error": "Операция недоступна · " + type(exc).__name__}
            print(json.dumps(reply), flush=True)
    finally:
        import web_runtime
        web_runtime.shutdown()
        import web_project
        web_project.close_static()
        if not legacy:
            stop()


if __name__ == "__main__":
    if "--host" in sys.argv:
        host()
    else:
        main()

"""Private Studio critic. Visual-first (photo-based) with optional direct delivery to agent inbox."""
import json
import re
import secrets
import threading
import time
from pathlib import Path
from companion import SYSTEM, connection, context, redact, request

DEFAULT = dict(
    mode="off",
    level="Обычный",
    role="Авто",
    rounds=2,
    wait=20,
    budget=50000,
    images=True,
    requirements=True,
    technical=True,
    auto_send=True,
    on_image=True,
)
ROLES = (
    "Авто",
    "Арт-директор",
    "Реализм",
    "Анимация",
    "Техническая проверка",
    "Геймдизайн",
    "Приёмка",
)
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")
FILE_TAG_RE = re.compile(r"\[Файлы обменника:\s*([^\]]+)\]")
SCHEMA = """
CREATE TABLE IF NOT EXISTS critic_settings(task TEXT PRIMARY KEY,prefs TEXT,spent INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS critiques(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task TEXT,
    rev INTEGER,
    stage TEXT,
    round INTEGER,
    state TEXT,
    answer TEXT,
    cost INTEGER,
    created REAL,
    frames TEXT DEFAULT '[]',
    sent INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS critiques_task_rev ON critiques(task,rev,id);
"""


def ensure_schema(db):
    db.execute("CREATE TABLE IF NOT EXISTS critic_settings(task TEXT PRIMARY KEY,prefs TEXT,spent INTEGER DEFAULT 0)")
    info = db.execute("PRAGMA table_info(critiques)").fetchall()
    cols = {r[1] for r in info}
    if not info:
        db.executescript(SCHEMA)
        return
    if "id" not in cols:
        db.execute("ALTER TABLE critiques RENAME TO critiques_old")
        db.execute("""
            CREATE TABLE critiques(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task TEXT,
                rev INTEGER,
                stage TEXT,
                round INTEGER,
                state TEXT,
                answer TEXT,
                cost INTEGER,
                created REAL,
                frames TEXT DEFAULT '[]',
                sent INTEGER DEFAULT 0
            )
        """)
        db.execute("""
            INSERT INTO critiques(task,rev,stage,round,state,answer,cost,created,frames,sent)
            SELECT task,rev,stage,round,state,answer,cost,created,'[]',0 FROM critiques_old
            ORDER BY created, rowid
        """)
        db.execute("DROP TABLE critiques_old")
        db.execute("CREATE INDEX IF NOT EXISTS critiques_task_rev ON critiques(task,rev,id)")
        return
    if "frames" not in cols:
        db.execute("ALTER TABLE critiques ADD COLUMN frames TEXT DEFAULT '[]'")
    if "sent" not in cols:
        db.execute("ALTER TABLE critiques ADD COLUMN sent INTEGER DEFAULT 0")
    db.execute("CREATE INDEX IF NOT EXISTS critiques_task_rev ON critiques(task,rev,id)")


def setup(path):
    with connection(path) as db:
        db.execute("BEGIN IMMEDIATE")
        ensure_schema(db)


def config(db, name):
    r = db.execute("SELECT * FROM critic_settings WHERE task=?", (name,)).fetchone()
    if not r:
        return DEFAULT.copy(), 0
    try:
        stored = json.loads(r["prefs"])
    except (TypeError, ValueError):
        stored = {}
    merged = dict(DEFAULT)
    if isinstance(stored, dict):
        merged.update(stored)
    return merged, r["spent"]


def _valid_exchange_image(exch_root: Path, raw_path):
    import exchange

    if not isinstance(raw_path, str):
        return None
    norm = raw_path.strip().replace("\\", "/")
    if not norm or norm.startswith("/"):
        return None
    group, _, file = norm.rpartition("/")
    if (group and group not in exchange.FOLDERS) or not exchange.valid(file):
        return None
    path = exch_root / group / file
    try:
        if (
            path.suffix.lower() not in IMAGE_EXTS
            or path.is_symlink()
            or path.resolve() != path.absolute()
            or not path.is_file()
        ):
            return None
        st = path.stat()
        if st.st_nlink != 1 or st.st_size <= 0 or st.st_size > 32 * 1024**2:
            return None
    except OSError:
        return None
    return f"{group}/{file}" if group else file


def collect_frames(db, root: Path, name: str, data: dict):
    """Return (agent_frames, ref_frames) with total <= 4 valid exchange image paths."""
    exch_root = root / "exchange"
    if not exch_root.is_dir():
        return [], []

    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}

    # 1. Gather user reference image candidates (from spec.files and user messages with file tags)
    ref_candidates = []
    seen_refs = set()
    spec_files = data.get("spec", {}).get("files") if isinstance(data.get("spec"), dict) else None
    if isinstance(spec_files, list):
        for f in spec_files:
            v = _valid_exchange_image(exch_root, f)
            if v and v not in seen_refs:
                seen_refs.add(v)
                ref_candidates.append(v)
    if "messages" in tables:
        for (body,) in db.execute(
            "SELECT body FROM messages WHERE task=? AND kind NOT IN ('reply','progress','image') ORDER BY seq DESC LIMIT 20",
            (name,),
        ).fetchall():
            if not isinstance(body, str):
                continue
            for m in FILE_TAG_RE.finditer(body):
                for item in m.group(1).split(","):
                    v = _valid_exchange_image(exch_root, item)
                    if v and v not in seen_refs:
                        seen_refs.add(v)
                        ref_candidates.append(v)

    ref_frames = ref_candidates[:1]
    agent_limit = 3 if ref_frames else 4
    agent_frames = []
    seen_agent = set(ref_frames)

    def add_agent(raw):
        if len(agent_frames) >= agent_limit:
            return
        v = _valid_exchange_image(exch_root, raw)
        if v and v not in seen_agent:
            seen_agent.add(v)
            agent_frames.append(v)

    # 2. Explicit review_frames from agent checkpoint
    explicit = data.get("review_frames")
    if isinstance(explicit, list):
        for raw in explicit:
            add_agent(raw)

    # 3. Recent preview images posted by the agent in this task's dialog
    if "messages" in tables and len(agent_frames) < agent_limit:
        for (body,) in db.execute(
            "SELECT body FROM messages WHERE task=? AND kind='image' ORDER BY seq DESC LIMIT 4",
            (name,),
        ).fetchall():
            add_agent(body)

    # 4. Recent renders/ and root exchange/ images created during this task's runs
    if len(agent_frames) < agent_limit and "runs" in tables:
        row = db.execute("SELECT min(started) FROM runs WHERE task=?", (name,)).fetchone()
        if row and row[0]:
            since = row[0] / 1e9 - 5.0
            candidates = []
            for sub in ("renders", ""):
                folder = exch_root / sub if sub else exch_root
                if not folder.is_dir():
                    continue
                try:
                    for entry in folder.iterdir():
                        if not entry.is_file() or entry.suffix.lower() not in IMAGE_EXTS:
                            continue
                        try:
                            mtime = entry.stat().st_mtime
                        except OSError:
                            continue
                        if mtime >= since:
                            rel = f"{sub}/{entry.name}" if sub else entry.name
                            if rel not in seen_refs:
                                candidates.append((mtime, rel))
                except OSError:
                    continue
            candidates.sort(key=lambda pair: pair[0], reverse=True)
            for _, rel in candidates:
                add_agent(rel)
                if len(agent_frames) >= agent_limit:
                    break

    return agent_frames, ref_frames


def deliver_to_agent(db, name, critique_id, rev, stage, state, answer, has_agent_frames=True):
    import dialog

    row = db.execute(
        "SELECT rev,body FROM revisions WHERE project=? ORDER BY rev DESC LIMIT 1",
        (name,),
    ).fetchone()
    if not row:
        raise ValueError("Работа не найдена")
    data = json.loads(row["body"])
    if not data.get("spec") or data.get("state") not in ("active", "prepared"):
        raise ValueError("Задача закрыта или не поддерживает сообщения агенту")

    if state == "fix":
        header = f"[Критик · {stage} · v{rev}] Перепроверь замечания по фото и исправь дефекты:\n"
    elif state == "unknown" and not has_agent_frames:
        header = f"[Критик · {stage} · v{rev}] Для визуальной проверки пришли скриншот или рендер результата (session image или renders/).\n"
    else:
        header = f"[Критик · {stage} · v{rev}]\n"
    text = (header + (answer or "").strip())[:2350]
    dialog.insert(
        db,
        name,
        dict(kind="change", text=text, nonce=secrets.token_hex(12)),
    )
    if critique_id is not None:
        db.execute("UPDATE critiques SET sent=1 WHERE id=?", (critique_id,))
    return True


def queue(db, name, rev, data, trigger, stage):
    ensure_schema(db)
    prefs, spent = config(db, name)
    mode = prefs["mode"]
    if trigger == "image":
        if mode not in ("major", "all") or not prefs.get("images", True) or not prefs.get("on_image", True):
            return
        in_flight = db.execute(
            "SELECT id,stage,round FROM critiques WHERE task=? AND state IN ('pending','running') ORDER BY id DESC LIMIT 1",
            (name,),
        ).fetchone()
        if in_flight:
            return dict(state="pending", wait=prefs["wait"], stage=in_flight["stage"], round=in_flight["round"])
    elif trigger != "manual" and (
        mode in ("off", "manual")
        or (mode == "final" and trigger != "finish")
        or (mode == "major" and trigger != "finish" and not stage)
    ):
        return

    plan = data.get("plan")
    done = sum(isinstance(x, dict) and x.get("state") == "done" for x in plan) if isinstance(plan, list) else 0
    stage = str(stage or ("Финал" if trigger == "finish" else "Превью" if trigger == "image" else "Этап " + str(done)))[:90]

    # Avoid stacking duplicate in-flight critiques for the exact same (task, rev)
    dup = db.execute(
        "SELECT id,stage,round FROM critiques WHERE task=? AND rev=? AND state IN ('pending','running') LIMIT 1",
        (name, rev),
    ).fetchone()
    if dup:
        return dict(state="pending", wait=prefs["wait"], stage=dup["stage"], round=dup["round"])

    count = db.execute(
        "SELECT count(*) FROM critiques WHERE task=? AND stage=? AND state NOT IN ('error','skip')",
        (name, stage),
    ).fetchone()[0]
    if count >= prefs["rounds"]:
        return dict(state="limit", answer="Round limit. Verify independently and continue.")
    if spent >= prefs["budget"]:
        return dict(state="skip", answer="Critic budget exhausted. Continue.")

    db.execute(
        "INSERT INTO critiques(task,rev,stage,round,state,answer,cost,created,frames,sent) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (name, rev, stage, count + 1, "pending", "", 0, time.time(), "[]", 0),
    )
    return dict(state="pending", wait=prefs["wait"], stage=stage, round=count + 1)


def panel(path, q):
    name = q["id"]
    setup(path)
    with connection(path) as db:
        db.execute("BEGIN IMMEDIATE")
        ensure_schema(db)
        row = db.execute(
            "SELECT rev,body FROM revisions WHERE project=? ORDER BY rev DESC LIMIT 1",
            (name,),
        ).fetchone()
        if not row:
            raise ValueError("Нет задачи")
        if "prefs" in q:
            raw_p = q["prefs"]
            p = {k: raw_p.get(k, DEFAULT[k]) for k in DEFAULT}
            if (
                p["mode"] not in ("off", "manual", "major", "all", "final")
                or p["role"] not in ROLES
                or p["level"] not in ("Мягкий", "Обычный", "Строгий")
                or p["rounds"] not in range(1, 6)
                or p["wait"] not in (15, 20, 30, 45, 60)
                or not 0 <= p["budget"] <= 10000000
                or any(type(p[k]) != bool for k in ("technical", "images", "requirements", "auto_send", "on_image"))
            ):
                raise ValueError("Проверьте параметры")
            db.execute(
                "INSERT INTO critic_settings(task,prefs) VALUES(?,?) ON CONFLICT(task) DO UPDATE SET prefs=excluded.prefs",
                (name, json.dumps(p)),
            )
            if p["mode"] == "off":
                db.execute(
                    "UPDATE critiques SET state='skip',answer='Отключено' WHERE task=? AND state='pending'",
                    (name,),
                )
        if q.get("send_id") is not None:
            item = db.execute(
                "SELECT * FROM critiques WHERE task=? AND id=?",
                (name, int(q["send_id"])),
            ).fetchone()
            if not item or not item["answer"]:
                raise ValueError("Замечание не найдено")
            try:
                frames_list = json.loads(item["frames"] or "[]")
            except (TypeError, ValueError):
                frames_list = []
            try:
                deliver_to_agent(
                    db,
                    name,
                    item["id"],
                    item["rev"],
                    item["stage"],
                    item["state"],
                    item["answer"],
                    bool(frames_list),
                )
            except ValueError:
                raise ValueError("Не удалось отправить замечание: задача закрыта или недоступна")
        prefs, spent = config(db, name)
        if q.get("manual") and prefs["mode"] != "off":
            res = queue(db, name, row["rev"], json.loads(row["body"]), "manual", "По запросу " + str(row["rev"]))
            if res["state"] != "pending":
                raise ValueError("Лимит проверок или бюджета")
        rows = db.execute(
            "SELECT * FROM critiques WHERE task=? ORDER BY id DESC LIMIT 20",
            (name,),
        ).fetchall()
        items = []
        for r in rows:
            d = dict(r)
            try:
                d["frames"] = json.loads(d.get("frames") or "[]")
            except (TypeError, ValueError):
                d["frames"] = []
            d["sent"] = bool(d.get("sent"))
            items.append(d)
        return dict(prefs=prefs, spent=spent, items=items)


def review(path, root, key, send=request, debounce=False):
    root = Path(root)
    with connection(path) as db:
        db.execute("BEGIN IMMEDIATE")
        ensure_schema(db)
        job = db.execute(
            "SELECT * FROM critiques WHERE state='pending' ORDER BY created, id LIMIT 1"
        ).fetchone()
        if not job:
            return
        if debounce and job["stage"] == "Превью" and time.time() - job["created"] < 3.0:
            return
        job_id, name, rev = job["id"], job["task"], job["rev"]
        prefs, _ = config(db, name)
        db.execute("UPDATE critiques SET state='running' WHERE id=?", (job_id,))

    all_frames = []
    agent_frames = []

    def finish(state, text, cost=0, refund=0, try_send=False):
        with connection(path) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "UPDATE critiques SET state=?,answer=?,cost=?,frames=? WHERE id=?",
                (state, text, cost, json.dumps(all_frames, ensure_ascii=False), job_id),
            )
            if refund:
                db.execute("UPDATE critic_settings SET spent=spent-? WHERE task=?", (refund, name))
            if try_send and prefs.get("auto_send", True) and (
                state == "fix" or (state == "unknown" and prefs.get("images", True) and not agent_frames)
            ):
                try:
                    deliver_to_agent(
                        db,
                        name,
                        job_id,
                        rev,
                        job["stage"],
                        state,
                        text,
                        bool(agent_frames),
                    )
                except ValueError:
                    pass

    reserve = 0
    try:
        if prefs["mode"] == "off" or time.time() - job["created"] > 120:
            return finish("skip", "Проверка устарела")
        secret = key()
        if not secret:
            return finish("skip", "Нет сохранённого ключа Nyxos")
        with connection(path) as db:
            current, info = context(db, name)
            if current != rev and job["stage"] != "Превью":
                return finish("skip", "Уже есть новая версия")
            rev_row = db.execute(
                "SELECT body FROM revisions WHERE project=? AND rev=?",
                (name, rev),
            ).fetchone()
            if not rev_row:
                return finish("skip", "Версия не найдена")
            data = json.loads(rev_row[0])
            prev = db.execute(
                "SELECT answer FROM critiques WHERE task=? AND stage=? AND id<? ORDER BY id DESC LIMIT 1",
                (name, job["stage"], job_id),
            ).fetchone()
            if prefs.get("images", True):
                agent_frames, ref_frames = collect_frames(db, root, name, data)
            else:
                agent_frames, ref_frames = [], []
        if not prefs["technical"]:
            for k in ("tools", "recent_failures"):
                info.pop(k, None)
        if not prefs["requirements"]:
            info.pop("requirements", None)

        all_frames = agent_frames + ref_frames
        notes = []
        if all_frames:
            import frame_review

            sheet = frame_review.review(root / "exchange", all_frames)
            if agent_frames:
                notes.append(
                    "Кадры результата агента: "
                    + ", ".join(f"{i + 1}: {p}" for i, p in enumerate(agent_frames))
                )
            if ref_frames:
                offset = len(agent_frames)
                notes.append(
                    "Референс пользователя: "
                    + ", ".join(f"{offset + i + 1}: {p}" for i, p in enumerate(ref_frames))
                )
            if not agent_frames:
                notes.append(
                    "Фото/рендеров результата от агента пока нет (приложен только референс). "
                    "НЕ оценивай внешний вид вслепую — если задача визуальная (3D, сцена, материалы, свет, UI, анимация), "
                    "верни UNKNOWN и попроси агента прислать скриншот/рендер (session image или renders/)."
                )
        elif prefs.get("images", True):
            sheet = None
            notes.append(
                "Фото/рендеров результата от агента пока нет. "
                "НЕ оценивай внешний вид вслепую — если задача визуальная (3D, сцена, материалы, свет, UI, анимация), "
                "верни UNKNOWN и попроси агента прислать скриншот/рендер (session image или renders/)."
            )
        else:
            sheet = None

        text = redact(json.dumps({k: str(v)[:1200] for k, v in info.items()}, ensure_ascii=False))
        prompt_text = (
            text
            + "\nЭтап " + redact(job["stage"])
            + "\nПредыдущая оценка " + (prev[0][:800] if prev else "—")
            + ("\n" + "\n".join(notes) if notes else "")
        )
        blocks = [dict(type="text", text=prompt_text)]
        if sheet:
            blocks.append(
                dict(type="image", source=dict(type="base64", media_type="image/jpeg", data=sheet["jpeg"]))
            )

        system = (
            SYSTEM
            + " Ты визуальный критик этапа. Специализация "
            + prefs["role"]
            + ", уровень "
            + prefs["level"]
            + ". В первую очередь оценивай приложенные фото/рендеры: геометрию, силуэт, пропорции, свет, материалы, пересечения/парящие части, артефакты, кадрирование и соответствие референсу пользователя (если он есть). "
            + "Ссылайся на номера кадров (Кадр 1, Кадр 2…). "
            + "Первая строка строго PASS, FIX или UNKNOWN. "
            + "При доказанном дефекте FIX дай до трёх конкретных замечаний и способ перепроверить. "
            + "Если фото результата отсутствуют, НЕ оценивай внешний вид вслепую — верни UNKNOWN и попроси агента прислать скриншот или рендер (session image или renders/). "
            + "Не требуй переделки стиля без оснований. Сверь прежние замечания. До 140 слов."
        )
        body = dict(
            model="claude-haiku-5-5",
            max_tokens=650,
            system=system,
            messages=[dict(role="user", content=blocks)],
        )
        hold = 500 + len((system + blocks[0]["text"]).encode()) // 10 + 500 * (len(blocks) - 1)
        with connection(path) as db:
            changed = db.execute(
                "UPDATE critic_settings SET spent=spent+? WHERE task=? AND spent+?<=?",
                (hold, name, hold, prefs["budget"]),
            ).rowcount
        if not changed:
            return finish("skip", "Изменены настройки или недостаточно бюджета")
        reserve = hold
        out = send(secret, body)
        answer = redact("\n".join(b["text"] for b in out["content"] if b.get("type") == "text")).strip()[:2500]
        u = out.get("usage") or {}
        cost = (
            (u["input_tokens"] + 5 * u["output_tokens"] + 9) // 10
            if all(type(u.get(k)) == int and u[k] >= 0 for k in ("input_tokens", "output_tokens"))
            else hold
        )
        label = answer.split("\n")[0].strip("* .").lower()
        finish(label if label in ("pass", "fix") else "unknown", answer or "Нет оценки", cost, hold - cost, try_send=True)
    except Exception:
        finish("error", "Не удалось проверить материалы или получить ответ. Продолжайте самостоятельно.", reserve)


def monitor(path, root, key):
    while True:
        time.sleep(1)
        try:
            if not path.exists():
                continue
            with connection(path) as db:
                if not db.execute("SELECT 1 FROM sqlite_master WHERE name='critiques'").fetchone():
                    continue
                if not db.execute("SELECT 1 FROM critiques WHERE state IN ('pending','running')").fetchone():
                    continue
                db.execute(
                    "UPDATE critiques SET state='error',answer='Проверка прервана' WHERE state='running' AND created<?",
                    (time.time() - 150,),
                )
            review(path, root, key, debounce=True)
        except Exception:
            time.sleep(4)

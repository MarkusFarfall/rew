"""Local-only MCP activity; no HTTP endpoint or disk storage."""

import json, re, secrets, time, threading, os
from collections import OrderedDict
import mcp

LOCK = threading.Lock()
LIMIT = 16384
ROWS = OrderedDict()
# Only timestamps per editor. Never send run identifiers to the UI.
LINKED = {}
OUTSIDE = {}
KEY = re.compile(
    r"(?i)password|passwd|secret|authorization|cookie|api[ _-]?key|token|credential|private[ _-]?key"
)
SECRET = re.compile(
    r"""(?i)(bearer\s+|(?:password|passwd|secret|api[_-]?key|token|authorization)["']?\s*[:=]\s*["']?|https?://[^\s#]+#)[^\s"';,}]+"""
)


def clean(x, token, depth=0):
    if depth > 12:
        return "…"
    if isinstance(x, dict):
        return {
            k: "•••"
            if KEY.search(k)
            or k in ("data", "blob")
            and isinstance(v, str)
            and len(v) > 1024
            else clean(v, token, depth + 1)
            for k, v in x.items()
        }
    if isinstance(x, list):
        return [clean(v, token, depth + 1) for v in x[:120]]
    if isinstance(x, str):
        x = x.replace(token, "•••")
        x = SECRET.sub(r"\1•••", x[: LIMIT + 1])
        return re.sub(r"[A-Za-z0-9+/=_-]{512,}", "[binary]", x)
    return x


def preview(obj, token):
    text = json.dumps(clean(obj, token), indent=2, ensure_ascii=False).replace(
        token, "•••"
    )
    return text if len(text) <= LIMIT else text[:LIMIT] + "\n… [сокращено]"


def publish(**row):
    with LOCK:
        print("STUDIO_TRACE " + json.dumps(row), flush=True)


def begin(handler, editor, body):
    try:
        if (
            not body
            or handler.headers.get("X-Studio-Probe") == os.environ["STUDIO_PROBE"]
        ):
            return
        msg = json.loads(body)
        method = msg.get("method")
        if method not in ("tools/call", "resources/read"):
            return
        params = msg.get("params", {})
        args = params.get("arguments", params)
        token = handler.cfg["token"]
        uid = secrets.token_hex(8)
        tool = params.get("name", method)
        code = args.get("code", "") if isinstance(args, dict) else ""
        if isinstance(code, str) and code:
            args = {k: v for k, v in args.items() if k != "code"}
        else:
            code = ""
        publish(
            uid=uid,
            editor=editor,
            linked=bool(handler.headers.get("X-Bridge-Run")) if method=="tools/call" else None,
            tool=clean(tool, token)[:150],
            at=int(time.time() * 1000),
            action=clean(str(args.get("action", "")), token)[:80]
            if isinstance(args, dict)
            else "",
            arguments=preview(args, token),
            code=clean(code, token)[:LIMIT]
            + ("\n… [сокращено]" if len(code) > LIMIT else ""),
            status="running",
        )
        return uid, msg.get("id"), token
    except Exception:
        return None


def finish(trace, raw, http, elapsed, complete):
    uid, rid, token = trace
    status = "unknown"
    text = "Соединение прервано. Проверьте состояние редактора."
    try:
        if http >= 400:
            status = "failed"
        if complete:
            msg = mcp.parse_body(raw.decode("utf8", "replace"), rid) or {}
            res = msg.get("result") or {}
            payload = res.get("structuredContent")
            failed = (
                msg.get("error")
                or res.get("isError")
                or (isinstance(payload, dict) and payload.get("success") is False)
            )
            if failed:
                status = "failed"
            elif http < 400 and "result" in msg:
                status = "returned"
            text = preview(msg.get("error") or payload or res or msg, token)
        elif len(raw) >= 262144:
            text = "Крупный ответ. Содержимое не сохранено."
    except Exception:
        text = "Не удалось разобрать ответ."
    publish(uid=uid, status=status, http=http, ms=int(elapsed * 1000), response=text)


def accept(raw):
    try:
        row = json.loads(raw)
        with LOCK:
            uid = row["uid"]
            if "tool" in row:
                ROWS[uid] = row
                editor = row.get("editor")
                if editor in ("blender","unity") and isinstance(row.get("linked"),bool):
                    now = time.monotonic()
                    if row["linked"]:
                        LINKED[editor] = now
                        OUTSIDE.pop(editor,None)
                    elif editor in LINKED and now-LINKED[editor] <= 1800:
                        OUTSIDE[editor] = now
                while len(ROWS) > 150:
                    ROWS.popitem(last=False)
            elif uid in ROWS:
                ROWS[uid].update(row)
    except Exception:
        pass


def detached():
    with LOCK:
        now = time.monotonic()
        return [e.title() for e,at in OUTSIDE.items() if now-at < 90]


def query(q):
    with LOCK:
        if q.get("clear"):
            ROWS.clear()
            LINKED.clear()
            OUTSIDE.clear()
        if q.get("uid"):
            return dict(ROWS.get(q["uid"], {}))
        return [
            {k: v for k, v in row.items() if k not in ("arguments", "code", "response")}
            for row in reversed(ROWS.values())
        ]

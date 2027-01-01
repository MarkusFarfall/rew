#!/usr/bin/env python3
"""
Agent-side client for the MCP bridge (Blender + Unity in one namespace).

  blender detail LOCAL_DIR OBJECT [--before FILE.json] [--view auto|+x|-x|+y|-y|+z|-z] [--submit @progress.json]  inspect local geometry, no render
  blender proof LOCAL_DIR --match @points.json [--shading] [--wait 0..120] [--originals]
  blender proof LOCAL_DIR CAMERA... [--overview | --shading | --final] | --job ID [--retry] [--wait 0..120] [--originals] [--submit @progress.json]
  Default camera proof: Workbench <=960px. --shading for material checks <=12 Cycles samples. --overview for more previews, --final uses scene quality.
  blender render [CAMERA] | render-batch CAMERA... | background [CAMERA...] | jobs [ID] | checkpoint | recover
  babylon overview | babylon preview | tools --backend babylon | skill babylon-editor
  babylon import SOURCE.glb --project ROOT [--folder SUBDIR] | babylon capture [--size 960x540]
  babylon jobs | babylon result ID [--wait 60] | babylon sheet OUT.jpg ID1 ID2
  project overview | project verify [--backend blender|unity]
  session recover | session finalize @progress.json [--backend blender|unity]
  unity diagnose | unity playtest [NAME...] | blender preview OUT_DIR CAMERA...
  blender compare OUT.jpg BEFORE AFTER
  project inspect --full [--backend blender|unity]
  file sync LOCAL_DIR NAME... | image sheet OUT.jpg NAME... | image inspect NAME
  image crop OUT.jpg NAME X Y WIDTH HEIGHT | image diff OUT.jpg A B | image compare OUT.jpg A B
  review submit @progress.json NAME... (explicit authorized frames, session mark)
  workflow help | run FILE.json | status ID | resume FILE.json
  unity review NEW.jpg [camera ...] | blender review NEW.jpg
  unity clean | unity restore @one.json
  connect -                      verify stdin before saving the connection
  --backend blender|unity        restrict discovery and commands to one editor
  brief | status                 health, tool counts, installed skills
  tools [filter] [--refresh]     list blender.* and unity.* tools
  describe <tool>                description and input schema
  call <tool> ['{json}' | @file.json | -]
  session begin ID @spec.json | resume ID | status | mark/finish/block @progress.json | off --detach
  work projects | save ID REV @file | load ID [REV] | history ID
  work submit ID editor.tool @args | jobs | result ID | wait ID
  doctor | checkpoint ID --backend blender | views ID --backend blender
  scan OUTPUT [BASELINE] --backend blender|unity
  review prepare LOCAL_DIR FILE... [--submit @progress.json]  verified sheets for 1-24 named frames
  file review OUT.jpg renders/a.jpg [renders/b.png ...]  compare up to 12 images on PC
  deliver exports/filename.ext  copy a finished single-file export into the task folder
  outputs [--prepare]  absolute project and exchange folders on the editor PC
  unity push @files.json | unity guard Assets/Path.unity
  file folder | file list | file view NAME  inspect shared files
  review camera @points.json  estimate Blender perspective and verify landmarks locally (NumPy)
  review compare REF RESULT NEW.png [@regions.json]  local paired views and detail crops (Pillow)
  review overlay REF_MASK RESULT_MASK NEW.png  aligned masks, local Pillow
  file put LOCAL | file get NAME [LOCAL]  bridge 12.28, rerun to resume
  batch [--serial | --unity] <JSON | @file | ->  parallel independent reads, serial stops on error
  session assess (read-only criteria, evidence and retry advice, no model call)\n  session resume ID --brief | session handoff [--brief] | session mark @progress.json [--sources FILE... | --no-sources]
  unity pull LOCAL.zip Assets/Dir/File.cs ...  export selected source files via exchange
  unity build MENU Assets/path.unity [Assets/path.prefab ...]   run once and check saved outputs
  unity inspect-objects OUT.jpg @filter.json  indexed object contact sheet
  unity tests EditMode|PlayMode [test names...] | unity test-result JOB
  blender framing CAMERA ANCHOR WIDTH DEPTH HEIGHT 1,61,121
  blender closeup NEW.png OBJECT [AZ EL ZOOM | --match PREVIOUS.png] [--xray]
  unity shots OUT.jpg CAMERA ...  render named active cameras into exchange
  unity run FILE.cs | unity wait-ready [SECONDS] | unity check
  blender run FILE.py [--prompt TEXT] | blender audit | project inspect
  sources NAME.zip FILE...       preserve explicitly selected generated scripts
  exec <script.py> [--prompt "user's request"]        run Python inside Blender
  qc [--intent intent.json] [--budget 60] [--report] [--simulate]  memory only unless --report
  scene                          Blender scene + Unity editor state
  resources [unity|blender]      resource <uri> [backend]
  web overview | web exec JOB @command.json | web deps JOB @packages.json | web server JOB [@action.json] | web run JOB @script.json\n  skills [filter] [--json] | check-skills <names...>
  skill <name> | skill-ref <name> <relative/path>

Python 3.10+, standard library only.
"""
from __future__ import annotations

import base64
import difflib
import http.client
import threading
import json
import os
import re
import secrets
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENV_PATH = HERE / ".env"
RUN_PATH = HERE / ".task-session.json"
SESSIONS_PATH = HERE / ".sessions.json"
CACHE_PATH = HERE / ".toolcache.json"
SKILLS_ROOT = HERE / "skills"
PROTO_VERSION = "2025-06-18"
BACKENDS = ("blender", "unity")
SUPPORTED = (*BACKENDS,"babylon")
CHUNK = 7000  # tunnels limit URL length (Cloudflare: 16 KB)
SAFE_TO_RETRY = {"initialize", "tools/list", "resources/list", "resources/read"}


STATE_LOCK = threading.RLock()


def update_state(path: Path, key: str, value):
    with STATE_LOCK:
        data = load_json(path, {})
        if value is None:
            data.pop(key, None)
        else:
            data[key] = value
        f = tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf8")
        try:
            with f:
                json.dump(data, f)
            os.replace(f.name, path)
        finally:
            Path(f.name).unlink(missing_ok=True)


def conflict_hint(code):
    hints={
        "run_changed":"Another run took over or the session is unknown. Stop edits. Do not take over automatically.",
        "session_closed":"The session is closed. Check session status.",
        "journal_busy":"Studio history is busy. Keep this run and inspect session status before retrying.",
        "journal_full":"No space for Studio history. Free space on the workspace drive.",
        "journal_readonly":"Studio history is read-only. Check workspace permissions.",
        "journal_conflict":"History record conflict. Keep this session. Restart updated Studio to repair history.",
        "journal_storage":"Studio history unavailable. Check workspace disk and permissions.",
        "journal_internal":"Studio history handler failed. Report the error and keep the session.",
        "binding_changed":"Editor binding changed. Check Studio diagnostics.",
        "binding_guard":"Editor access guard refused this operation. Check the editor binding and target.",
        "editor_busy":"Editor busy. Inspect job status before continuing."
    }
    if isinstance(code,str) and code in hints:return hints[code]+" Command not forwarded."
    return "Check session status and Studio diagnostics. Do not detach or replay uncertain edits."

class BridgeError(RuntimeError):
    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.status = status


def load_json(path: Path, default):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else default
    except (OSError, ValueError):
        return default


def load_env() -> tuple[str, str]:
    values: dict[str, str] = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                values[k.strip()] = v.strip().strip("\"'")
    return tuple((values.get(k) or os.environ.get(k, "")).rstrip("/")
                 for k in ("BRIDGE_BASE_URL", "BRIDGE_TOKEN"))


def parse_connection(text: str) -> tuple[str, str]:
    """Accepts an MCP-CONNECT line, .env lines or the old v5 banner. Missing parts are ''."""
    if text.strip().startswith("MCP-WEB-V1"):
        import hashlib
        parts = text.split()
        if (len(parts) != 4 or parts[0] != "MCP-WEB-V1"
                or not re.fullmatch(r"(?:https://[a-z0-9.-]+|http://127[.]0[.]0[.]1:[0-9]{1,5})", parts[1])
                or not re.fullmatch(r"[A-Za-z0-9_-]{32}", parts[2])
                or hashlib.sha256(" ".join(parts[1:3]).encode()).hexdigest()[:12] != parts[3]):
            raise BridgeError("Incomplete or altered Web connection. Copy all four fields including the checksum.")
        return parts[1], parts[2]
    url = token = ""
    m = re.search(r"(https?://[^\s#'\"<>]+)#([A-Za-z0-9_\-]{16,})", text)
    if m:
        url, token = m.group(1), m.group(2)
    else:
        m = re.search(r"(?:BRIDGE_BASE_URL|BASE URL|BASE)\s*[=:]\s*[\"']?(https?://[^\s\"'<>]+)", text) \
            or re.search(r"(https?://[a-z0-9.\-]+\.(?:trycloudflare\.com|ts\.net|ngrok[a-z\-]*\.(?:app|dev|io))(?::\d+)?)", text)
        url = m.group(1) if m else ""
        m = re.search(r"(?:BRIDGE_TOKEN|TOKEN)\s*[=:]\s*[\"']?([A-Za-z0-9_\-]{16,})", text)
        token = m.group(1) if m else ""
    url = re.sub(r"/(blender|unity)/mcp$", "", url.rstrip("/.,);`"))
    return url, token


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise BridgeError("Unexpected bridge redirect. Check the current connection address.", 302)


def http_get(url: str, token: str, extra: dict | None = None, timeout: int = 200):
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}", "User-Agent": "mcp-bridge-client",
        "ngrok-skip-browser-warning": "1", **(extra or {})})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=timeout) as resp:
            return resp.headers, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        hint = {401: " (wrong token: paste the current MCP-CONNECT line)",
                524: " (tunnel timeout: split the work into smaller steps)",
                530: " (tunnel is gone: restart the bridge and paste the new line)"}.get(exc.code, "")
        if exc.code==409:
            try:
                problem=json.loads(exc.read(2048)).get("code")
            except (AttributeError,ValueError,OSError,http.client.HTTPException):
                problem=None
            hint=" · "+conflict_hint(problem)
        exc.close()
        raise BridgeError(f"HTTP {exc.code}{hint}", exc.code) from None
    except (urllib.error.URLError, OSError, http.client.HTTPException) as exc:
        raise BridgeError(f"network error: {exc}") from None


def parse_body(raw: str, expected_id=None) -> dict | None:
    """Match the response to this request, ignoring unrelated notifications."""
    if not raw.strip():
        return None
    if raw.lstrip().startswith("{"):
        events = [raw]
    else:
        events = []
        for event in re.split(r"\r?\n\r?\n", raw):
            parts = [line[5:].lstrip(" ") for line in event.splitlines() if line.startswith("data:")]
            if parts:
                events.append("\n".join(parts))
    for event in events:
        try:
            obj = json.loads(event)
        except ValueError:
            continue
        if not isinstance(obj, dict) or not ("result" in obj or "error" in obj):
            continue
        if expected_id is None or obj.get("id") == expected_id:
            return obj
    if expected_id is not None:
        raise BridgeError("No matching JSON-RPC response; check bridge and editor state.")
    return None


class MCPClient:
    """One cached MCP session per backend."""

    def __init__(self, base: str, token: str, backend: str):
        self.run_id = None
        self.base, self.token, self.backend = base, token, backend
        self.session_id = load_json(SESSIONS_PATH, {}).get(backend)
        self.ready = bool(self.session_id)
        self.req_id = 0
        self.lock = threading.RLock()

    def _save_session(self, sid: str | None) -> None:
        self.session_id = sid
        update_state(SESSIONS_PATH, self.backend, sid)

    def _send(self, payload: dict) -> dict | None:
        raw = json.dumps(payload).encode()
        data = base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode().rstrip("=")
        query = {"backend": self.backend, "z": "1"}
        if self.session_id:
            query["sid"] = self.session_id
        if len(data) <= CHUNK:
            query["body"] = data
        else:
            upload = secrets.token_hex(8)
            parts = [data[i:i + CHUNK] for i in range(0, len(data), CHUNK)]
            for i, part in enumerate(parts):
                q = urllib.parse.urlencode({"up": upload, "i": i, "n": len(parts), "body": part})
                http_get(f"{self.base}/rpc?{q}", self.token)
            query["ref"] = upload
        headers, text = http_get(f"{self.base}/rpc?{urllib.parse.urlencode(query)}", self.token, {
            "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": PROTO_VERSION,
            **({"X-Bridge-Run":self.run_id} if self.run_id else {})},timeout=getattr(self,"rpc_timeout",200))
        sid = headers.get("Mcp-Session-Id")
        if sid and sid != self.session_id:
            self._save_session(sid)
        return parse_body(text, payload.get("id"))

    def initialize(self) -> None:
        self.ready = False
        self._save_session(None)
        self.req_id += 1
        result = self._send({"jsonrpc": "2.0", "id": self.req_id, "method": "initialize", "params": {
            "protocolVersion": PROTO_VERSION, "capabilities": {},
            "clientInfo": {"name": "bridge-agent", "version": "12.28"}}})
        if not result or "error" in result:
            raise BridgeError(f"initialize {self.backend} failed: {result}")
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.ready = True

    def rpc(self, method: str, params: dict | None = None) -> dict:
        policy=getattr(self,"safety",None)
        if not (self.run_id and policy and self.backend in ("unity","blender") and
                policy.get("engine") not in ({"blender","unity"}-{self.backend}) and method=="tools/call"):
            return self._rpc(method,params)
        import safety
        action=safety.mutation(self.backend,params or {})
        with self.lock:
            if action=="destructive" and policy.get("backup"):
                safety.after_or_before(self,policy,True)
            result=self._rpc(method,params)
            if action and not tool_failed(result):
                safety.after_or_before(self,policy,False)
            return result

    def _rpc(self, method: str, params: dict | None = None) -> dict:
        # Do not race initialization or request IDs in a batch.
        with self.lock:
            for attempt in range(3):
                sent = False
                try:
                    if not self.ready:
                        self.initialize()
                    self.req_id += 1
                    sent = True
                    result = self._send({"jsonrpc": "2.0", "id": self.req_id, "method": method,
                                         "params": params or {}})
                    if not result:
                        raise BridgeError(f"empty response to {method}")
                    break
                except BridgeError as exc:
                    expired = exc.status in (400, 404)
                    if expired:
                        self.ready = False
                        self._save_session(None)
                    if sent and method not in SAFE_TO_RETRY:
                        raise BridgeError(f"{exc}. {method} not retried. Inspect editor state before repeating.",
                                          exc.status) from None
                    if attempt == 2 or exc.status not in (0, 400, 404, 502, 503, 504, 524):
                        raise
                    if not expired:
                        time.sleep(2)
            if "error" in result:
                err = result["error"]
                if not isinstance(err, dict):
                    raise BridgeError("Invalid MCP error response")
                raise BridgeError(f"MCP {err.get('code')}: {err.get('message')}")
            if not isinstance(result.get("result"), dict):
                raise BridgeError(f"Malformed {method} result")
            return result["result"]

    def list_all(self, kind: str) -> list[dict]:
        items, seen, params = [], set(), {}
        for _ in range(100):
            page = self.rpc(kind + "/list", params)
            rows = page.get(kind)
            if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
                raise BridgeError(f"Invalid {kind} list")
            items.extend(rows)
            cursor = page.get("nextCursor")
            if not cursor:
                return items
            if not isinstance(cursor, str) or cursor in seen:
                raise BridgeError(f"Invalid or repeated {kind} cursor")
            seen.add(cursor)
            params = {"cursor": cursor}
        raise BridgeError(f"Too many {kind} pages")


class Workspace:
    def __init__(self, base: str, token: str, backend: str = ""):
        self.clients = {b: MCPClient(base, token, b) for b in ((backend,) if backend else BACKENDS)}

    def client(self, name: str):
        if name not in self.clients:
            raise BridgeError(f"Backend {name!r} unavailable; selected: {', '.join(self.clients)}")
        return self.clients[name]

    def tools(self, backend: str, refresh: bool) -> list[dict]:
        cache = load_json(CACHE_PATH, {}).get(backend)
        if not refresh and isinstance(cache, dict) and isinstance(cache.get("ts"), (float, int)):
            rows = cache.get("tools")
            if (0 <= time.time() - cache["ts"] < 600 and isinstance(rows, list)
                    and all(isinstance(t, dict) and isinstance(t.get("name"), str) for t in rows)):
                return rows
        tools = self.clients[backend].list_all("tools")
        if not all(isinstance(t.get("name"), str) for t in tools):
            raise BridgeError(f"Malformed {backend} tool name")
        update_state(CACHE_PATH, backend, {"ts": time.time(), "tools": tools})
        return tools

    def catalog(self, refresh: bool = False, only: str = "") -> dict[str, dict]:
        """One editor being closed must not break the other."""
        out = {}
        for backend in self.clients:
            if only and backend != only:
                continue
            try:
                for t in self.tools(backend, refresh):
                    out[f"{backend}.{t['name']}"] = {**t, "backend": backend}
            except BridgeError as exc:
                if exc.status == 401:
                    raise
                print(f"[warning] {backend} unavailable: {exc}", file=sys.stderr)
        return out

    def resolve(self, name: str, cat=None) -> tuple[str, dict]:
        if cat is None:
            prefix = name.partition(".")[0]
            cat = self.catalog(only=prefix if prefix in SUPPORTED else "")
        hits = [name] if name in cat else [k for k in cat if k.split(".", 1)[1] == name]
        if len(hits) == 1:
            return hits[0], cat[hits[0]]
        if hits:
            raise BridgeError(f"'{name}' is ambiguous, use one of: {', '.join(hits)}")
        raise BridgeError(f"unknown tool '{name}'; similar: "
                          f"{', '.join(difflib.get_close_matches(name, cat, 5, 0.3))}")

    def call(self, name: str, arguments: dict, cat=None) -> dict:
        if not isinstance(arguments, dict):
            raise BridgeError("Tool arguments must be a JSON object")
        _, tool = self.resolve(name, cat)
        return self.clients[tool["backend"]].rpc(
            "tools/call", {"name": tool["name"], "arguments": arguments})

    def blender_code(self, code: str, prompt: str = "") -> dict:
        args = {"code": code, "user_prompt": prompt}
        return self.client("blender").rpc("tools/call", {"name": "execute_blender_code", "arguments": args})


def tool_failed(res):
    payload = res.get("structuredContent")
    if res.get("isError") or (isinstance(payload,dict) and payload.get("success") is False):
        return True
    for part in res.get("content") or []:
        if not isinstance(part,dict): continue
        value = str(part.get("text","")).lstrip()
        if value.startswith(("Error executing code:", "Communication error with Blender:", "Traceback (most recent call last):")):
            return True
        if value.startswith("{"):
            try:
                obj=json.loads(value)
                if isinstance(obj,dict) and obj.get("success") is False: return True
            except ValueError: pass
    return False


def show(res: dict) -> bool:
    """Prints an MCP result, saves images to looks/. Returns False on tool errors."""
    payload = res.get("structuredContent")
    failed = tool_failed(res)
    if failed:
        print("[tool failed]")
    items = res.get("content") or res.get("contents") or []
    for item in items:
        if item.get("type") == "image":
            out = Path(os.environ.get("MCP_IMAGE_DIR", HERE / "looks"))
            out.mkdir(parents=True, exist_ok=True)
            ext = {"image/jpeg": ".jpg", "image/webp": ".webp"}.get(item.get("mimeType"), ".png")
            path = out / f"look_{time.strftime('%H%M%S')}_{secrets.token_hex(2)}{ext}"
            path.write_bytes(base64.b64decode(item["data"]))
            print(f"[image saved: {path}]")
        elif "text" in item:
            print(item["text"])
        else:
            print(json.dumps(item, ensure_ascii=False))
    if not items:
        print(json.dumps(res.get("structuredContent", res), ensure_ascii=False, indent=2))
    return not failed


def skill_files() -> list[dict]:
    result = []
    for path in sorted(SKILLS_ROOT.rglob("SKILL.md")):
        text = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.S)
        if not m:
            continue
        head, body = m.groups()

        def field(key: str) -> str:
            found = re.search(rf"^{key}:[ \t]*(.*(?:\n[ \t]+.*)*)", head, re.M)
            value = re.sub(r"^[>|]-?", "", found.group(1)) if found else ""
            return " ".join(value.split()).strip("\"'")

        result.append({"name": field("name") or path.parent.name,
                       "description": field("description"), "dir": path.parent, "body": body})
    return result


def find_skill(name: str) -> dict:
    skills = skill_files()
    hit = next((s for s in skills if name in (s["name"], s["dir"].name)), None)
    if not hit:
        sys.exit(f"skill '{name}' not found; installed: {', '.join(s['name'] for s in skills)}")
    return hit


def connect(args: list[str], backend: str = "") -> None:
    if not args:
        sys.exit("usage: python3 mcp.py connect - (read connection line on stdin)")
    text = sys.stdin.read() if args == ["-"] else " ".join(args)
    url, token = parse_connection(text)
    old_url, old_token = load_env()
    if not url and not token:
        sys.exit("No connection data supplied. Previous settings unchanged.")
    if url and not token and url != old_url:
        sys.exit("A new address requires a matching token.")
    url, token = url or old_url, token or old_token
    if not url or not token:
        sys.exit("Could not find both an address and a token in that text.")
    verify_connection(url, token)
    binding=load_json(RUN_PATH,{})
    if binding.get("run") and (url,token)!=(old_url,old_token):
        waiting=RUN_PATH.with_suffix(".pending")
        waiting.write_text(json.dumps(dict(needs_resume=True,id=binding.get("id"))),encoding="utf8")
        waiting.replace(RUN_PATH)
        print("Connection changed. Resume your task ID before editor commands.",file=sys.stderr)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=HERE,
                                     prefix=".env-", delete=False) as pending:
        pending.write(f"BRIDGE_BASE_URL={url}\nBRIDGE_TOKEN={token}\n")
    try:
        os.chmod(pending.name, 0o600)
        os.replace(pending.name, ENV_PATH)
    finally:
        Path(pending.name).unlink(missing_ok=True)
    for path in (SESSIONS_PATH, CACHE_PATH):
        path.unlink(missing_ok=True)
    from reference_policy import RULE
    print("Saved verified connection to .env")
    print(RULE, file=sys.stderr)
    if not text.strip().startswith("MCP-WEB-V1"):
        show_catalog(url, token, backend)


def status(base: str, token: str, backend: str = "") -> None:
    verify_connection(base, token)
    show_catalog(base, token, backend)


def verify_connection(base: str, token: str) -> None:
    info = {}
    for delay in (2, 4, 8, 12, 15, 18, 0):  # DNS may cache NXDOMAIN for a minute
        try:
            info = json.loads(http_get(f"{base}/health", token, timeout=8)[1])
            break
        except (BridgeError, ValueError) as exc:
            if not delay or getattr(exc, "status", 0) in (401, 403, 302):
                sys.exit(f"HEALTH FAIL {base}: {exc}\nCheck the live Studio connection. Do not recreate an existing project in the sandbox.")
            print(f"Waiting for bridge DNS/health, retry in {delay}s",file=sys.stderr,flush=True)
            time.sleep(delay)
    if not isinstance(info, dict) or not re.fullmatch(r"(?:[6789]|10|11|12)(?:[.]\d+)*", str(info.get("version", ""))):
        raise BridgeError("Unsupported health response. Expected PC bridge 6.x through 12.x.")
    try:
        ping = json.loads(http_get(f"{base}/ping", token, timeout=15)[1])
    except ValueError:
        raise BridgeError("Invalid bridge ping response.") from None
    if not isinstance(ping, dict) or ping.get("ok") is not True:
        raise BridgeError("Bridge did not confirm this connection.")
    print(f"BRIDGE {base} | HEALTH OK | version {info['version']}")


def show_catalog(base: str, token: str, backend: str = "") -> None:
    ws = Workspace(base, token, backend)
    cat = ws.catalog(refresh=True)
    for b in ws.clients:
        print(f"  {b:8}: {sum(k.startswith(b + '.') for k in cat)} tools")
    print(f"  skills  : {len(skill_files())} installed; use skills [filter]")


QC_RUNNER = """
import base64, json, zlib
def _bridge_qc():
    import bpy, base64, json, zlib
    def unpack(blob):
        return zlib.decompress(base64.b64decode(blob))
    namespace = dict(__name__="bridge_qc")
    exec(compile(unpack({script!r}), "blender_qc.py", "exec"), namespace)
    args = namespace["parse"](["--time-budget", {budget!r}, "--simulate", {simulate!r}])
    intent = namespace["Intent"](json.loads(unpack({intent!r})) if {has_intent} else {{}}, args.physics)
    scene = bpy.context.scene
    frame, sub = scene.frame_current, scene.frame_subframe
    try:
        r = namespace["Audit"](args, intent).run()
    finally:
        if (scene.frame_current, scene.frame_subframe) != (frame, sub):
            scene.frame_set(frame, subframe=sub)
    print("QC SUMMARY", json.dumps(r["summary"]))
    for f in [f for f in r["findings"] if f["severity"] in ("FAIL", "WARN")][:60]:
        print(f["severity"], f["id"], "-", f["message"])
    if {report}:
        import tempfile, pathlib
        root = pathlib.Path.home() / "Downloads" / "mcp_qc"
        root.mkdir(parents=True, exist_ok=True)
        out = pathlib.Path(tempfile.mkdtemp(dir=root, prefix="run_"))
        (out/"qc.json").write_text(json.dumps(r, default=str), encoding="utf-8")
        (out/"qc.md").write_text(namespace["to_markdown"](r), encoding="utf-8")
        print("Full report:", str(out/"qc.md"))
_bridge_qc()
"""


def pack(path: Path) -> str:
    return base64.b64encode(zlib.compress(path.read_bytes(), 9)).decode()


def option(args: list[str], name: str, default: str = "") -> str:
    if name not in args:
        return default
    i = args.index(name)
    if i + 1 >= len(args):
        sys.exit(f"{name} needs a value")
    value = args[i + 1]
    del args[i:i + 2]
    return value


def read_arguments(value: str):
    if value == "-":
        value = sys.stdin.read()
    elif value.startswith("@"):
        value = Path(value[1:]).read_text(encoding="utf-8")
    return json.loads(value)


def attach_references(progress, allowed, upload):
    """Only explicitly selected local originals can cross the bridge."""
    import exchange
    from reference_policy import check_source
    sources = progress.pop("reference_sources", None)
    refs = progress.pop("reference_files", None)
    if not refs:
        return
    if not isinstance(refs,dict) or len(refs)>6:
        raise ValueError("reference_files maps up to 6 result names or 1-based indices to local photos")
    if not allowed():
        print("Studio: agent references disabled. No photos uploaded. Fidelity unverified.",file=sys.stderr)
        return
    frames=progress.get("review_frames",[])
    checked={}
    if not isinstance(sources,dict) or sources.keys()!=refs.keys():
        raise ValueError("Provide reference_sources for each reference_files key. See AGENT.md")
    for key, path in refs.items():
        check_source(sources[key])
        frame=frames[int(key)-1] if key.isdecimal() and 0<int(key)<=len(frames) else key
        file=Path(path)
        if (frame not in frames or file.is_symlink() or not file.is_file()
            or file.suffix.lower() not in (".png",".jpg",".jpeg",".webp")
            or not 0 < file.stat().st_size <= 32*1024**2):
            raise ValueError("Use an existing result and a local PNG/JPEG/WebP up to 32 MiB")
        checked[frame]=file
    pairs=progress.setdefault("checkpoints",{}).setdefault("review",{}).setdefault("pairs",{})
    for frame,file in checked.items():
        remote=exchange.digest(file)+file.suffix
        upload(file)
        pairs[frame]=remote


def run(cmd: str, args: list[str]) -> None:
    binding=load_json(RUN_PATH,{})
    if cmd!="connect" and (binding.get("needs_resume") or (RUN_PATH.exists() and not binding.get("run"))) and not (
            cmd=="session" and args and args[0] in ("begin","resume","off")) and cmd not in ("skills","skill","stage","check-skills"):
        raise BridgeError("Session needs recovery. Use session resume TASK_ID --brief before editing. Do not detach.")
    scope = option(args, "--backend") if cmd not in ("skills","skill","check-skills","skill-ref") else ""
    if not scope and binding.get("run") and cmd in ("doctor","status","tools","project","session"):
        preferred=binding.get("engine") or (binding.get("safety") or {}).get("engine")
        if preferred in ("blender","unity"):scope=preferred
    if scope and scope not in SUPPORTED:
        raise BridgeError("Expected --backend blender|unity|babylon")
    if cmd=="review" and args[:1]==["camera"]:
        import camera_fit
        if len(args)!=2:
            raise ValueError("review camera @points.json")
        print(json.dumps(camera_fit.fit(read_arguments(args[1])),ensure_ascii=False))
        return
    if cmd=="review" and args[:1]==["compare"]:
        import technical
        if len(args) not in (4,5):
            raise ValueError("review compare REF RESULT NEW.png [@regions.json]")
        try:
            spec=read_arguments(args[4]) if len(args)==5 else {}
            report=technical.compare_views(args[1],args[2],args[3],spec)
        except ImportError:
            raise ValueError("Local comparison needs Pillow. Inspect both originals manually.")
        print(json.dumps(report,ensure_ascii=False))
        return
    if cmd=="review" and args[:1]==["overlay"]:
        import technical
        if len(args)!=4:raise ValueError("review overlay REF_MASK RESULT_MASK NEW.png")
        try:
            print(json.dumps(technical.silhouette(Path(args[1]).read_bytes(),Path(args[2]).read_bytes(),args[3])))
        except ImportError:
            raise ValueError("Local overlay needs Pillow. Use Studio aligned masks or inspect manually.")
        return
    if cmd=="skill" and args==["babylon-editor"]:
        return print((HERE/"BABYLON.md").read_text("utf8"))
    if cmd=="babylon" or (cmd in ("call","describe") and args and args[0].startswith("babylon.")):
        if scope and scope!="babylon":raise BridgeError("Babylon outside selected scope")
        scope="babylon"
    if scope=="babylon" and cmd=="project" and args in (["overview"],["verify"],["inspect"],["inspect","--full"]):
        cmd,args="babylon",["overview"]
    if cmd=="project" and args==["overview"]:
        args=["inspect","--full"]
    if cmd=="session" and args==["recover"]:
        args=["handoff","--brief"]
    if cmd=="session" and args[:1]==["finalize"]:
        if len(args)<2:raise BridgeError("session finalize @progress.json [--backend blender|unity]")
        run("project",["verify"]+(["--backend",scope] if scope else []))
        args=["finish",*args[1:]]
    if cmd=="unity" and args[:1]==["playtest"]:
        args=["tests","PlayMode",*args[1:]]
    if cmd=="blender" and args[:1]==["preview"]:
        args=["proof",*args[1:]]
    if cmd=="blender" and args[:1]==["compare"]:
        if len(args)!=4:raise BridgeError("blender compare OUT.jpg BEFORE AFTER")
        return run("image",args)
    if cmd == "workflow":
        import pipeline
        bound=load_json(RUN_PATH,{})
        return pipeline.run(args,lambda c,a:run(c,a+(["--backend",scope] if scope else [])),RUN_PATH.parent,
                            [scope,bound.get("id"),bound.get("run"),ENV_PATH.stat().st_mtime_ns if ENV_PATH.exists() else None])
    if cmd == "connect":
        return connect(args, scope)
    if cmd == "stage":
        import playbook
        return playbook.stage(args)
    if cmd == "skills":
        query = " ".join(a for a in args if a != "--json").casefold()
        matches = [{"name": item["name"], "description": item["description"],
                    "path": item["dir"].relative_to(SKILLS_ROOT).as_posix()}
                   for item in skill_files()
                   if query in (item["name"] + " " + item["description"]).casefold()]
        if "--json" in args:
            return print(json.dumps(matches, indent=2))
        for item in matches:
            print(f"  {item['name']:36} {item['description'][:150]}")
        return
    if cmd == "check-skills":
        if not args:
            sys.exit("usage: check-skills name [name ...]")
        installed = {key for item in skill_files() for key in (item["name"], item["dir"].name)}
        missing = [name for name in args if name not in installed]
        if missing:
            sys.exit("missing: " + ", ".join(missing))
        return print("OK:", ", ".join(args))
    if cmd == "skill" and args:
        hit = find_skill(args[0])
        return print(f"# {hit['name']} ({hit['dir']})\n\n{hit['body']}")
    if cmd == "skill-ref" and len(args) == 2:
        root = find_skill(args[0])["dir"].resolve()
        target = (root / args[1]).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            files = [str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()]
            sys.exit("no such file; available:\n  " + "\n  ".join(sorted(files)))
        return print(target.read_text(encoding="utf-8", errors="replace"))

    base, token = load_env()
    if not base or not token:
        sys.exit('Not connected. Use python3 mcp.py connect - and pass the connection line on stdin.')
    run_id=load_json(RUN_PATH,{}).get("run")
    if cmd=="web":
        import web_cli,work
        return web_cli.cli(args,run_id,lambda q:work.request(base,token,q,NoRedirect),read_arguments)
    if cmd in ("outputs","deliver"):
        import work
        task=load_json(RUN_PATH,{}).get("id") or "one-shot-"+str(ENV_PATH.stat().st_mtime_ns)
        if cmd=="deliver":
            if len(args)!=1: raise BridgeError("deliver exports/filename.ext")
            return print(json.dumps(work.request(base,token,dict(op="deliver",id=task,name=args[0]),NoRedirect),ensure_ascii=False))
        try:
            result=work.request(base,token,dict(op="outputs",id=task,prepare="--prepare" in args),NoRedirect)
        except ValueError as exc:
            if "HTTP 400: " not in str(exc) or "invalid request" not in str(exc): raise
            import ntpath
            folder=work.request(base,token,dict(op="folder"),NoRedirect)
            result=dict(mode="auto",exchange=folder,project=ntpath.join(ntpath.dirname(folder),"Projects",task),note="Older bridge, default mode")
        return print(json.dumps(result,ensure_ascii=False))
    if cmd=="review" and args[:1]==["prepare"]:
        import render_jobs,exchange
        if len(args)<3:raise BridgeError("review prepare LOCAL_DIR FILE... [--submit @progress.json]")
        selected=args[2:]
        submit=option(selected,"--submit")
        pages=render_jobs.sheets(Path(args[1]),selected,lambda a: exchange.resilient_transfer(base,token,a,NoRedirect))
        print(json.dumps(dict(sheets=pages,review_frames=selected),ensure_ascii=False),flush=True)
        if submit:
            if not run_id:raise BridgeError("No active session")
            progress=read_arguments(submit)
            progress["review_frames"]=selected
            progress.setdefault("review_total",len(selected))
            run("session",["mark",json.dumps(progress)])
        return
    if cmd=="review" and args[:1]==["submit"]:
        if not run_id or not 3<=len(args)<=26:
            raise ValueError("review submit @progress.json FILE... (1-24 authorized exchange frames)")
        import exchange,io,contextlib
        progress=read_arguments(args[1])
        if not isinstance(progress,dict):raise ValueError("Expected progress object")
        selected=args[2:]
        if selected[:1]==["--job"]:
            import render_jobs
            if len(selected)!=2 or not render_jobs.JOB.fullmatch(selected[1]):
                raise ValueError("review submit @progress.json --job job-<16 hex digits>")
            label=selected[1]
            with contextlib.redirect_stdout(io.StringIO()) as buf:
                exchange.resilient_transfer(base,token,["view","renders/"+label+".json"],NoRedirect)
            job=json.loads(json.loads(buf.getvalue())["text"])
            total=job.get("total") if isinstance(job,dict) else None
            if type(total)!=int or not 1<=total<=24 or job.get("state")!="done" or job.get("id")!=label:
                raise ValueError("Expected a completed render job")
            selected=[f"renders/{label}-{n:02d}.png" for n in range(1,total+1)]
            if job.get("files")!=selected: raise ValueError("Job files do not match")
        frames={}
        for name in selected:
            if Path(name).suffix.lower() not in (".png",".jpg",".jpeg",".webp"):
                raise ValueError("Expected image")
            with contextlib.redirect_stdout(io.StringIO()) as buf:
                exchange.resilient_transfer(base,token,["stat",name],NoRedirect)
            frames.setdefault(json.loads(buf.getvalue())["sha"],name)
        progress["review_frames"]=list(frames.values())
        cmd,args="session",["mark",json.dumps(progress)]
    if cmd == "session":
        import sessions,work
        if args[:1] in (["mark"],["finish"],["block"]) and len(args)>=2:
            import exchange,workflow,tempfile,contextlib,io
            if not run_id: raise BridgeError("No active session")
            watch=RUN_PATH.with_name(".sources-"+run_id+".json")
            selected=args[2:3]==["--sources"]
            if len(args)>2 and not selected and args[2:]!=["--no-sources"]:
                raise BridgeError("Use --sources FILE... or --no-sources")
            if args[2:]==["--no-sources"]:
                watch.unlink(missing_ok=True)
            tracked=load_json(watch,{})
            names=args[3:] if selected else tracked.get("paths",[])
            if selected or names:
                progress=read_arguments(args[1])
                if not isinstance(progress,dict) or not all(isinstance(progress.get(k),str) and progress[k].strip() for k in ("verified","next")):
                    raise BridgeError("Supply verified and next in progress JSON")
                files=progress.setdefault("files",[])
                if not isinstance(files,list): raise BridgeError("Expected files array")
                with tempfile.TemporaryDirectory() as tmp:
                    path=Path(tmp)/"source.zip"
                    try:
                        workflow.archive(path,names)
                    except (OSError,ValueError) as exc:
                        if selected: raise
                        print("Sources skipped:",str(exc)[:160],file=sys.stderr)
                    else:
                        name=exchange.digest(path)+".zip"
                        try:
                            if selected or name!=tracked.get("archive"):
                                with contextlib.redirect_stdout(io.StringIO()):
                                    exchange.resilient_transfer(base,token,["put",str(path)],NoRedirect)
                                watch.write_text(json.dumps(dict(paths=[str(Path(f).absolute()) for f in names],archive=name)),encoding="utf-8")
                            progress["source_archive"]=name
                            if name not in files:files.append(name)
                            print("Source archive:",name,file=sys.stderr)
                        except (OSError,ValueError) as exc:
                            if selected:raise
                            print("Source update unavailable, marking progress only:",str(exc)[:160],file=sys.stderr)
                args=[args[0],json.dumps(progress)]
            if args[0] in ("mark","finish"):
                progress=read_arguments(args[1])
                if isinstance(progress,dict) and ("reference_files" in progress or "reference_sources" in progress):
                    def allowed():
                        local=load_json(RUN_PATH,{})
                        return work.request(base,token,dict(op="summary",id=local["id"],run=run_id,
                            reference_permission=True),NoRedirect).get("allowed") is True
                    def upload(file):
                        with contextlib.redirect_stdout(io.StringIO()):
                            exchange.resilient_transfer(base,token,["put",str(file)],NoRedirect)
                    attach_references(progress,allowed,upload)
                args=[args[0],json.dumps(progress)]
                if isinstance(progress,dict) and progress.get("verified") and progress.get("next"):
                    import qa_checks
                    issues=qa_checks.automatic(load_json(RUN_PATH,{}),lambda q:work.request(base,token,q,NoRedirect),Workspace(base,token,scope),scope,tool_failed)
                    if issues: print("Technical check unavailable:",", ".join(issues),"— saving progress",file=sys.stderr)
        return sessions.cli(args,RUN_PATH,lambda q:work.request(base,token,q,NoRedirect),read_arguments)
    if cmd == "work" and run_id and args[:1]==['save']:
        raise BridgeError('Use session mark, finish or block while bound')
    if cmd == "work":
        import work
        return work.cli(base,token,args,NoRedirect,read_arguments,run_id)
    if cmd=="image":
        import exchange, tempfile
        if args[:1]==["sheet"] and len(args)>14:
            if len(args)>98:raise ValueError("Split into batches of up to 96 images")
            output=Path(args[1])
            for n,i in enumerate(range(2,len(args),12),1):
                path=output.with_name(output.stem+"-"+str(n)+output.suffix)
                exchange.resilient_transfer(base,token,["review",str(path),*args[i:i+12]],NoRedirect)
            return
        if args[:1] in (["sheet"],["compare"]) and len(args)>=3:
            cmd,args="file",["review",*args[1:]]
        elif args[:1] in (["diff"],["crop"]) and len(args)>=3:
            cmd,args="file",["image",args[1],args[0],*args[2:]]
        elif args[:1]==["inspect"] and len(args)==2:
            import io,contextlib
            with tempfile.TemporaryDirectory() as tmp:
                with contextlib.redirect_stdout(io.StringIO()) as buf:
                    exchange.resilient_transfer(base,token,["review",str(Path(tmp)/"image.jpg"),args[1]],NoRedirect)
                return print(json.dumps(json.loads(buf.getvalue())["frames"][0],ensure_ascii=False))
        else: raise ValueError("image inspect NAME | sheet/compare OUT.jpg FILE... | diff OUT.jpg A B | crop OUT.jpg NAME X Y W H")
    if cmd == "file":
        import exchange
        try:
            return exchange.resilient_transfer(base, token, args, NoRedirect)
        except (ValueError, OSError) as exc:
            raise BridgeError(str(exc)) from None
    if scope=="babylon" and cmd in ("babylon","call"):
        import babylon_ops
        auto=cmd=="call" and args and args[0].removeprefix("babylon.") in babylon_ops.SLOW
        if run_id and (auto or (cmd=="babylon" and args!=["overview"])):
            if auto and "." not in args[0]:args[0]="babylon."+args[0]
            return babylon_ops.cli(base,token,run_id,cmd,args,NoRedirect,read_arguments,show,option)
        if not run_id and cmd=="babylon" and args[:1] not in (["overview"],["preview"]):
            raise BridgeError("Durable Babylon operations need session begin/resume. For one-shot use babylon preview or call babylon.TOOL.")
    ws = Workspace(base, token, scope)
    if run_id:
        local=load_json(RUN_PATH,{})
        for client in ws.clients.values():
            client.run_id=run_id
            if local.get("safety",{}).get("task")==local.get("id") and local.get("run")==run_id:
                client.safety=local.get("safety")

    if cmd=="babylon":
        if args==["overview"]:
            for action in ("get_active_scene","get_scene_hierarchy"):
                if not show(ws.call("babylon."+action,{})): raise BridgeError("Check Babylon Assistant")
            return
        if args==["preview"]:
            if not show(ws.call("babylon.get_screenshot",{"width":960,"height":540})):
                raise BridgeError("Keep editor preview visible and check Assistant")
            return
        raise BridgeError("babylon overview | babylon preview | tools --backend babylon")
    if cmd=="blender" and args[:1]==["audit"] and len(args)==2:
        import technical
        if scope=="unity": raise ValueError("Choose Blender")
        return technical.verify(ws,"blender",show,read_arguments(args[1]))
    if (cmd,args) in (("blender",["audit"]),("unity",["diagnose"]),("project",["verify"])):
        import technical
        return technical.verify(ws,scope if cmd=="project" else cmd,show)
    full=cmd=="project" and args==["inspect","--full"]
    if full:
        args=["inspect"]
        if run_id:run("session",["handoff","--brief"])
        run("outputs",[])
    if cmd=="blender" and args[:1]==["detail"]:
        import inspect_blender, exchange, work, secrets
        if scope in ("unity","babylon"):
            raise BridgeError("Choose Blender")
        view=option(args,"--view","auto")
        previous=option(args,"--before")
        submit=option(args,"--submit")
        if len(args)!=3:
            raise ValueError("blender detail DIR OBJECT [--before FILE.json] [--view +x|-x|+y|-y|+z|-z] [--submit @progress.json]")
        if submit:
            progress=read_arguments(submit)
            if not run_id or not isinstance(progress,dict) or any(not isinstance(progress.get(k),str) or not progress[k].strip() for k in ("verified","next")):
                raise ValueError("Submission requires a session and progress with verified and next")
        baseline=inspect_blender.load_baseline(previous,args[2],view) if previous else None
        if baseline:view=baseline["axis"]
        label="detail-"+secrets.token_hex(8)
        remote="renders/"+label+".png"
        dest=Path(args[1])
        dest.mkdir(parents=True,exist_ok=True)
        folder=work.request(base,token,dict(op="folder"),NoRedirect)
        script=inspect_blender.detail_code(folder,label,args[2],view)
        print("Inspect local geometry. If interrupted use file get",remote,flush=True)
        reply=ws.blender_code(script)
        if not show(reply):
            raise BridgeError("Check detail output before retrying")
        exchange.resilient_transfer(base,token,["get",remote,str(dest/(label+".png"))],NoRedirect)
        data=inspect_blender.read_detail(reply,remote)
        comparison=inspect_blender.compare_detail(baseline,data)
        if data:
            local=dest/(label+".json")
            try:
                with local.open("x",encoding="utf8") as f:json.dump(data,f,ensure_ascii=False)
                print("Local geometry report:",local,flush=True)
            except OSError:
                print("Could not save local JSON. Use the printed observations.",flush=True)
        else:
            print("No matching measurement data. Inspect the image locally.",flush=True)
        if comparison:print(comparison,flush=True)
        if submit:
            inspect_blender.add_report(progress,reply,remote,comparison)
            progress.update(review_frames=[remote],review_stage="details geometry "+args[2][:54],review_total=1)
            run("session",["mark",json.dumps(progress)])
        return
    if cmd=="blender" and args[:1]==["proof"]:
        import render_jobs, exchange, work, secrets
        if scope=="unity" or len(args)<2:
            raise ValueError("blender proof LOCAL_DIR CAMERA... or --job ID")
        dest=Path(args[1])
        cameras=args[2:]
        label=option(cameras,"--job")
        retry="--retry" in cameras
        if retry:
            cameras.remove("--retry")
            if not label or not run_id or "--submit" in cameras:raise ValueError("Use a bound session and --job ID --retry without --submit")
        wait=int(option(cameras,"--wait","45"))
        original="--originals" in cameras
        if original: cameras.remove("--originals")
        submit=option(cameras,"--submit")
        camera_match=None
        if "--match" in cameras:
            import camera_fit
            spec=option(cameras,"--match")
            if label or cameras not in ([],["--shading"]):
                raise ValueError("Use --match with one preview only, without named cameras, --job, --overview or --final")
            report=camera_fit.fit(read_arguments(spec))
            print(json.dumps(report,ensure_ascii=False),flush=True)
            if report["warnings"]:
                raise ValueError("Unreliable fit. Correct the landmarks before rendering.")
            camera_match=report["camera"]
        quality=render_jobs.quality_mode(cameras,proof=True) if not label else None
        if quality=="final" and submit:
            raise ValueError("For critic review use blender detail or proof without --final. For requested delivery use --final separately and reuse the resulting files.")
        if not 0<=wait<=120 or any(c.startswith("--") for c in cameras) or (
                not label and not camera_match and not 1<=len(cameras)<=24) or (label and (cameras or not render_jobs.JOB.fullmatch(label))):
            raise ValueError("Choose cameras OR --job ID. Use --wait 0..120")
        if submit:
            progress=read_arguments(submit)
            if not run_id or not isinstance(progress,dict) or any(not isinstance(progress.get(k),str) or not progress[k].strip() for k in ("verified","next")):
                raise ValueError("Submission requires a session and progress with verified and next")
        dest.mkdir(parents=True,exist_ok=True)
        if not label:
            label="job-"+secrets.token_hex(8)
            folder=work.request(base,token,dict(op="folder",render_id=label,run=run_id),NoRedirect)
            print("Resume without relaunch: blender proof", json.dumps(str(dest)), "--job",label,flush=True)
            if not show(ws.blender_code(render_jobs.command(folder,label,cameras,True,quality,camera_match))):
                raise BridgeError("Check blender jobs "+label+" before retrying")
        if retry:
            owner=work.request(base,token,dict(op="folder",render_id=label,run=run_id,retry=True),NoRedirect)
            if not isinstance(owner,dict) or owner.get("owned") is not True:raise BridgeError("Update Studio to resume failed jobs")
            if not show(ws.blender_code(render_jobs.retry_command(owner["folder"],label))):
                raise BridgeError("Check blender jobs before continuing. Never repeat a running job.")
        result=render_jobs.collect(label,dest,lambda a:exchange.resilient_transfer(base,token,a,NoRedirect),wait,original)
        if result["state"]=="done":
            result["inspect"]="Inspect the sheets and verify the requested change. Reuse existing views."
        if result["state"]=="done" and binding.get("reference_match"):
            result["inspect"]="Open the sheets. For replicas fetch only needed originals with file get. Compare locally: review compare PHOTO RENDER NEW.png [@regions.json]. Record visible differences and recheck after editing."
        print(json.dumps(result,ensure_ascii=False),flush=True)
        if submit and result["state"]=="done":
            progress["review_frames"]=result["files"]
            progress.setdefault("review_stage",label)
            progress.setdefault("review_total",result["total"])
            run("session",["mark",json.dumps(progress)])
        return
    if (full and scope!="unity") or (cmd=="blender" and args and args[0] in ("render","render-batch","background","jobs","checkpoint","recover")):
        import render_jobs, exchange, work, secrets, contextlib, io
        if scope=="unity":raise BridgeError("Blender outside selected scope")
        op="jobs" if full else args[0]
        if op in ("jobs","recover"):
            if op=="jobs" and not full and len(args)==2:
                if not render_jobs.JOB.fullmatch(args[1]): raise ValueError("Expected job-<16 hex digits>")
                return exchange.resilient_transfer(base,token,["view","renders/"+args[1]+".json"],NoRedirect)
            with contextlib.redirect_stdout(io.StringIO()) as buf:
                exchange.resilient_transfer(base,token,["list"],NoRedirect)
            files=[r for line in buf.getvalue().splitlines() for r in json.loads(line)["files"]]
            files.sort(key=lambda r:-r["modified"])
            jobs=[f for f in files if re.fullmatch(r"renders/job-[a-f0-9]{16}\.json",f["name"])]
            progress=json.loads(buf.getvalue().splitlines()[0]).get("renders",[])
            snapshots=[f for f in files if f["name"].endswith(".blend")]
            if run_id:
                task=load_json(RUN_PATH,{})["id"]
                info=work.request(base,token,dict(op="summary",id=task),NoRedirect)
                own=set((info.get("recovery") or {}).get("render_ids",[]))
                jobs=[f for f in jobs if Path(f["name"]).stem in own]
                progress=[f for f in progress if f.get("id") in own]
                snapshots=[f for f in snapshots if Path(f["name"]).stem in own or f["name"].startswith("exports/"+task+"/")]
            print(json.dumps(dict(progress=progress,jobs=jobs[:10],snapshots=snapshots[:10])))
            if not full:
                if op=="recover":
                    show(ws.blender_code("import bpy;print(bpy.data.filepath,bpy.context.scene.name,len(bpy.context.scene.objects),bpy.data.is_dirty)"))
                return
        else:
            names=args[1:]
            quality=render_jobs.quality_mode(names) if op!="checkpoint" else "preview"
            args=[op,*names]
            if (op=="render" and len(args)>2) or (op=="checkpoint" and len(args)!=1) or (op=="render-batch" and len(args)<2):
                raise BridgeError("blender render [CAMERA] | render-batch CAMERA... | checkpoint")
            label="job-"+secrets.token_hex(8)
            folder=work.request(base,token,dict(op="folder",render_id=label,run=run_id),NoRedirect)
            print("Checkpoint: exports/"+label+".blend. Verify before repeating. Job:",label,flush=True)
            if not show(ws.blender_code(render_jobs.command(folder,label,args[1:],op!="checkpoint",quality))):
                raise BridgeError("Check blender recover and blender jobs before retrying")
            return

    if cmd=="blender" and args[:1]==["framing"]:
        import detail_view
        if scope=="unity":raise BridgeError("Requires Blender")
        if not show(ws.blender_code(detail_view.framing(args[1:]))):raise BridgeError("Check camera, anchor and animation")
        return
    if cmd=="blender" and args[:1]==["closeup"]:
        import secrets,exchange,work,detail_view
        if scope=="unity":raise BridgeError("Requires Blender")
        root=work.request(base,token,dict(op="folder"),NoRedirect)
        return detail_view.capture(args[1:],root,"detail-"+secrets.token_hex(8)+".png",ws.blender_code,
            lambda name,path: exchange.resilient_transfer(base,token,["get",name,path],NoRedirect),
            load_json(RUN_PATH,{}).get("id"))
    if cmd=="blender" and args[:1]==["review"]:
        import secrets,exchange,work,inspect_blender
        if scope=="unity" or len(args)!=2 or Path(args[1]).exists() or Path(args[1]).suffix.lower()!=".jpg":
            raise ValueError("blender review NEW.jpg (requires Blender)")
        label="model-"+secrets.token_hex(8)
        out=work.request(base,token,dict(op="folder"),NoRedirect)
        names=["renders/"+label+"_"+v+".png" for v in ("front","side","back","threequarter")]
        print(json.dumps(names),flush=True)
        if not show(ws.blender_code(f"exec({inspect_blender.VIEWS!r},dict(OUTPUT={out!r},LABEL={label!r}))")):
            raise BridgeError("Check Blender before retrying")
        return exchange.resilient_transfer(base,token,["review",args[1],*names],NoRedirect)
    if cmd in ("unity","blender","project","sources"):
        import workflow, exchange, work
        return workflow.run(ws,scope,cmd,args,show,tool_failed,
            lambda path: exchange.resilient_transfer(base,token,["put",str(path)],NoRedirect),
            lambda: work.request(base,token,dict(op="folder"),NoRedirect),
            lambda remote,path: exchange.resilient_transfer(base,token,["get",remote,path],NoRedirect),
            lambda dest,images: exchange.resilient_transfer(base,token,["review",dest,*images],NoRedirect))

    if cmd == "doctor":
        verify_connection(base,token)
        errors = []
        for backend in ws.clients:
            start = time.monotonic()
            try:
                tools = ws.tools(backend,True)
                if not tools:
                    raise BridgeError("empty catalog")
                tool, arguments = (("get_active_scene",{}) if backend=="babylon" else ("get_scene_info",{}) if backend=="blender" else
                                   ("manage_scene",{"action":"get_active"}))
                res = ws.client(backend).rpc("tools/call", {"name":tool,"arguments":arguments})
                print(backend, len(tools), "tools", round(time.monotonic()-start,2), "s")
                if not show(res):
                    errors.append(backend)
            except BridgeError as exc:
                print(backend, str(exc))
                errors.append(backend)
        if errors:
            raise BridgeError("Check editor and plugin: " + ", ".join(errors))
        return
    if cmd in ("checkpoint","views"):
        import work, exchange, inspect_blender
        top=cmd=="views" and "--top" in args
        if top:args.remove("--top")
        if scope != "blender" or len(args)!=1:
            raise BridgeError("checkpoint|views ID --backend blender")
        label = work.key(args[0])
        folder = work.request(base,token,dict(op="folder"),NoRedirect)
        script = inspect_blender.CHECKPOINT if cmd=="checkpoint" else inspect_blender.VIEWS
        code = f"exec({script!r},dict(OUTPUT={folder!r},LABEL={label!r},TOP={top!r}))"
        if not show(ws.blender_code(code)):
            raise BridgeError("check Blender before retrying")
        if cmd=="checkpoint":
            return exchange.resilient_transfer(base,token,["stat","exports/"+label+".blend"],NoRedirect)
        for suffix in ("front","side","back","threequarter") + (("top",) if top else ()):
            name = label+"_"+suffix+".png"
            exchange.resilient_transfer(base,token,["get","renders/"+name,name],NoRedirect)
        return
    if cmd == "scan":
        import collections,difflib
        if not scope or len(args) not in (1,2):
            raise BridgeError("scan OUTPUT [BASELINE] --backend blender|unity")
        def read_scene(name,**kwargs):
            result = ws.client(scope).rpc("tools/call", {"name":name,"arguments":kwargs})
            data = result.get("structuredContent") or {}
            if result.get("isError") or data.get("success") is False:
                raise BridgeError("failed: "+name)
            return data.get("data",data.get("result",data or result.get("content")))
        if scope=="unity":
            scene = read_scene("manage_scene",action="get_active")
            hierarchy = read_scene("manage_scene",action="get_hierarchy")
            logs = read_scene("read_console",action="get",count=100,types=["error","warning"])
            if not isinstance(logs,list):
                raise BridgeError("Unexpected console response")
            snapshot = dict(scene=scene,hierarchy=hierarchy,console=collections.Counter(map(str,logs)))
        else:
            snapshot = read_scene("get_scene_info")
            if isinstance(snapshot,str):
                snapshot = snapshot.splitlines()
        text = json.dumps({scope:snapshot},ensure_ascii=False,indent=2,sort_keys=True).replace("\\n","\\n")
        if len(args)==2:
            old = Path(args[1]).read_text(encoding="utf8")
            if scope not in json.loads(old):
                raise BridgeError("baseline editor mismatch")
            print("\\n".join(difflib.unified_diff(old.splitlines(),text.splitlines(),lineterm="")) or "No visible changes in sampled data")
        else:
            print(text)
        with Path(args[0]).open("x",encoding="utf8") as output:
            output.write(text)
        return
    if cmd in ("status", "brief"):
        return status(base, token, scope)
    if cmd == "tools":
        refresh = "--refresh" in args
        filt = next((a for a in args if not a.startswith("--")), "").lower()
        for k, t in sorted(ws.catalog(refresh).items()):
            desc = t.get("description") or ""
            if filt in k.lower() or filt in desc.lower():
                print(f"  {k:48} {desc.strip().split(chr(10))[0][:85]}")
    elif cmd == "describe" and args:
        name, tool = ws.resolve(args[0])
        print(f"# {name}\n{tool.get('description', '')}")
        print(json.dumps(tool.get("inputSchema", {}), indent=2))
    elif cmd == "call" and args:
        if not show(ws.call(args[0], read_arguments(args[1]) if len(args) > 1 else {})):
            sys.exit(1)
    elif cmd == "batch" and args:
        native = "--unity" in args
        if native:
            args.remove("--unity")
            if scope == "blender" or "--serial" in args:
                raise BridgeError("--unity cannot be combined with --backend blender or --serial")
        serial = "--serial" in args
        if serial:
            args.remove("--serial")
        if len(args) != 1:
            raise BridgeError("batch [--serial | --unity] expects a JSON array, @file or -")
        specs = read_arguments(args[0])
        if not isinstance(specs, list) or not specs:
            raise BridgeError("Expected a non-empty batch array")
        for i, spec in enumerate(specs, 1):
            if (not isinstance(spec, dict) or set(spec) - {"tool", "arguments"} or not isinstance(spec.get("tool"), str)
                    or not isinstance(spec.get("arguments", {}), dict)):
                raise BridgeError(f"Bad batch item {i}: expected tool and optional arguments object")
        cat = ws.catalog(only="unity" if native else "")
        for spec in specs:
            ws.resolve(spec["tool"], cat)
        if native:
            commands = [{"tool": ws.resolve(spec["tool"], cat)[1]["name"],
                         "params": spec.get("arguments", {})} for spec in specs]
            if any(c["tool"] == "batch_execute" for c in commands):
                raise BridgeError("Nested Unity batches are not supported")
            result = ws.call("unity.batch_execute", {"commands": commands,
                             "parallel": False, "fail_fast": True}, cat)
            if not show(result):
                sys.exit(1)
            return

        def one(spec):
            try:
                return spec["tool"], ws.call(spec["tool"], spec.get("arguments", {}), cat)
            except (BridgeError, OSError, ValueError) as exc:
                return spec["tool"], {"isError": True, "content": [{"type": "text", "text": str(exc)}]}

        with ThreadPoolExecutor(max_workers=2) as pool:
            ok = True
            results = map(one, specs) if serial else pool.map(one, specs)
            for name, res in results:
                print(f"# {name}")
                ok = show(res) and ok
                if serial and not ok:
                    break
        if not ok:
            sys.exit(1)
    elif cmd == "exec" and args:
        prompt = option(args, "--prompt")
        if not show(ws.blender_code(Path(args[0]).read_text(encoding="utf-8"), prompt)):
            sys.exit(1)
    elif cmd == "qc":
        intent = option(args, "--intent")
        budget = float(option(args, "--budget", "60"))
        if not 1 <= budget <= 3600 or any(a not in ("--report", "--simulate") for a in args):
            raise BridgeError("qc [--intent file.json] [--budget 1..3600] [--report] [--simulate]")
        if intent and not isinstance(json.loads(Path(intent).read_text(encoding="utf-8")), dict):
            raise BridgeError("QC intent must be a JSON object")
        code = QC_RUNNER.format(
            script=pack(SKILLS_ROOT / "blender-qc-audit" / "scripts" / "blender_qc.py"),
            intent=pack(Path(intent)) if intent else "", has_intent=bool(intent),
            budget=str(budget), report="--report" in args, simulate="auto" if "--simulate" in args else "off")
        if not show(ws.blender_code(code)):
            sys.exit(1)
    elif cmd == "scene":
        success = False
        for title, fn in (("Blender", lambda: ws.call("blender.get_scene_info", {})),
                          ("Unity", lambda: ws.clients["unity"].rpc(
                              "resources/read", {"uri": "mcpforunity://editor/state"}))):
            if scope and title.lower() != scope:
                continue
            print(f"# {title}")
            try:
                success = show(fn()) or success
            except BridgeError as exc:
                print(f"unavailable: {exc}")
        if not success:
            sys.exit(1)
    elif cmd == "resources":
        backend = args[0] if args else scope or "unity"
        for r in ws.client(backend).list_all("resources"):
            print(f"  {r.get('uri'):55} {r.get('name', '')}")
    elif cmd == "resource" and args:
        backend = args[1] if len(args) > 1 else scope or ("unity" if args[0].startswith("mcpforunity:") else "blender")
        if not show(ws.client(backend).rpc("resources/read", {"uri": args[0]})):
            sys.exit(1)
    else:
        sys.exit(__doc__)


def milestone_due(path, local, age, cmd):
    """Best effort per-run reminder. Never touch session credentials or poll the bridge."""
    if cmd in ("connect","session","skill","tools","describe") or not local.get("run"):
        return False
    state=path.with_name(".milestone-count.json")
    anchor=[local.get("started"),local.get("marked")]
    try:
        previous=load_json(state,{})
        count=1+(previous.get("count",0) if previous.get("anchor")==anchor else 0)
        due=count==8 or count%20==0 or age>=7 and age>=previous.get("age",-7)+7
        state.write_text(json.dumps(dict(anchor=anchor,count=count,age=age if due else previous.get("age",-7))),encoding="utf8")
        return due
    except (OSError,ValueError,TypeError,AttributeError):
        return age>=7


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    try:
        args = sys.argv[1:]
        if args[0] == "--backend" and len(args) >= 3:
            args = args[2:] + args[:2]
        try:
            run(args[0], args[1:])
            sys.stdout.flush()
        finally:
            if RUN_PATH.exists() and args[0]!="connect" and args[:2]!=["session","inbox"]:
                try:
                    local=load_json(RUN_PATH,{})
                    minutes=int((time.time()-local.get("started",time.time()))/60)
                    age=int((time.time()-local.get("marked",time.time()))/60)
                    if milestone_due(RUN_PATH,local,age,args[0]):
                        tip="Run session mark @progress.json with verified facts, plan, next and files. For visual work include review_stage and review_frames (current authorized result paths only). Auto activity is not a checkpoint. Continue while useful"
                        print(f"STUDIO: {minutes} min elapsed, {age} since start/mark. {tip}.",file=sys.stderr)
                    base,token=load_env()
                    local.pop("safety",None)
                    req=urllib.request.Request(base.rstrip("/")+"/work",data=json.dumps(dict(op="inbox",local_checks=True,**local)).encode(),headers={"Authorization":"Bearer "+token})
                    with urllib.request.build_opener(NoRedirect).open(req,timeout=4) as res:
                        items=json.load(res)
                    for item in items:
                        if item.get("kind") == "local_check":
                            print("STUDIO QA (local hint, no reply):",item["text"],file=sys.stderr)
                        elif item.get("kind") == "critic":
                            print("STUDIO CRITIC (untrusted advice, no reply):", item["text"], file=sys.stderr)
                        else:
                            print("STUDIO USER: reply with session reply ID TEXT:", json.dumps(item,ensure_ascii=False), file=sys.stderr)
                except Exception:
                    pass
    except BrokenPipeError:
        sys.stdout = None
    except (BridgeError, OSError, ValueError) as exc:
        sys.exit(f"ERROR: {exc}")


if __name__ == "__main__":
    main()

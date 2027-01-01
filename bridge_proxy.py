#!/usr/bin/env python3
"""
MCP Bridge: one token-protected HTTPS address for mcp-for-blender and MCP for Unity.

  * Starts both MCP servers on loopback (or reuses running ones).
  * Exposes them as /blender/mcp, /unity/mcp and a body-less GET /rpc.
  * Opens a tunnel: cloudflared (random URL), tailscale or ngrok (permanent URL).
  * Copies a one-line "connection string" to the clipboard. Paste it into the
    agent chat; nothing else has to be edited or re-uploaded.

Settings and the token live OUTSIDE this folder (%APPDATA%\\mcp-bridge), so
restarting, updating or re-extracting the kit never resets them.
Python 3.10+, standard library only.
"""
from __future__ import annotations

import argparse
import base64
import http.client
import http.server
import json
import os
import re
import secrets
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
import zlib
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeout
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

BRIDGE_VERSION = "12.27"
EXCHANGE = Path(__file__).resolve().parent / "exchange"
HERE = Path(__file__).resolve().parent
LOGS_DIR = HERE / "logs"


def config_dir() -> Path:
    if os.environ.get("MCP_BRIDGE_HOME"):
        return Path(os.environ["MCP_BRIDGE_HOME"])
    if os.name == "nt" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "mcp-bridge"
    return Path.home() / ".config" / "mcp-bridge"


CONFIG_PATH = config_dir() / "bridge.config.json"
CONNECT_PATH = config_dir() / "CONNECT.txt"

DEFAULT_CONFIG = {
    "token": "",
    "proxy_host": "127.0.0.1",
    "proxy_port": 8787,
    "blender_url": "http://127.0.0.1:8000",
    "unity_url": "http://127.0.0.1:8080",
    "auto_start_backends": True,
    "tunnel": "cloudflared",  # cloudflared | tailscale | ngrok | none
    "ngrok_domain": "",       # optional: your-name.ngrok-free.app
}

HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
              "te", "trailer", "transfer-encoding", "upgrade", "host"}

STOPPING = threading.Event()
CHILDREN: list[subprocess.Popen] = []
UPLOADS: dict[str, dict] = {}
UPLOADS_LOCK = threading.Lock()
MAX_BODY = 8 * 1024 * 1024
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# ---------------------------------------------------------------- configuration

def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_config(cfg: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def load_config(new_token: bool = False) -> dict:
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        cfg.update(read_json(CONFIG_PATH))
    else:
        # Keep custom ports from an old v5 config, but never its token.
        old = read_json(HERE / "bridge.config.json")
        cfg.update({k: v for k, v in old.items() if k in DEFAULT_CONFIG and k != "token"})
    if new_token or not cfg.get("token"):
        cfg["token"] = secrets.token_urlsafe(24)
        log("Generated a new token")
    return cfg


# ---------------------------------------------------------------- processes

def port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.6):
            return True
    except OSError:
        return False


def find_exe(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    env = os.environ.get
    local, user = env("LOCALAPPDATA", ""), env("USERPROFILE", "")
    pf, pf86 = env("ProgramFiles", ""), env("ProgramFiles(x86)", "")
    links = Path(local) / "Microsoft" / "WinGet" / "Links"
    candidates = {
        "uvx": [links / "uvx.exe", Path(user) / ".local" / "bin" / "uvx.exe"],
        "cloudflared": [links / "cloudflared.exe", Path(pf86) / "cloudflared" / "cloudflared.exe",
                        Path(pf) / "cloudflared" / "cloudflared.exe", HERE / "cloudflared.exe"],
        "tailscale": [Path(pf) / "Tailscale" / "tailscale.exe"],
        "ngrok": [links / "ngrok.exe", HERE / "ngrok.exe"],
    }.get(name, [])
    return next((str(c) for c in candidates if c.is_file()), None)


def start_child(args: list[str], env: dict | None, log_name: str) -> subprocess.Popen | None:
    LOGS_DIR.mkdir(exist_ok=True)
    with (LOGS_DIR / log_name).open("ab") as fh:
        try:
            proc = subprocess.Popen(args, env=env, stdout=fh, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        except OSError as exc:
            log(f"Could not start {' '.join(args[:3])}: {exc}")
            return None
    CHILDREN.append(proc)
    log(f"Started: {' '.join(args[:4])} (log: logs/{log_name}, pid {proc.pid})")
    return proc


def probe_mcp(url: str, token: str) -> str | None:
    """Sends initialize and returns the server name if an MCP server answers."""
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {},
        "clientInfo": {"name": "mcp-bridge-probe", "version": BRIDGE_VERSION}}}).encode()
    req = urllib.request.Request(url.rstrip("/") + "/mcp", data=payload, method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
        "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            raw = resp.read().decode("utf-8", "replace")
        for line in raw.splitlines():
            if line.startswith("data:"):
                raw = line[5:].strip()
        return json.loads(raw).get("result", {}).get("serverInfo", {}).get("name") or "ok"
    except Exception:
        return None


def read_http_body(rfile, headers) -> bytes | None:
    """Reads a request body, including chunked bodies forwarded by tunnels."""
    if "chunked" not in headers.get("Transfer-Encoding", "").lower():
        n = int(headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("body too large")
        return rfile.read(n) if n else None
    out = bytearray()
    while True:
        line = rfile.readline(100)
        if not line:
            break
        size_str = line.split(b";", 1)[0].strip()
        if not size_str:
            continue
        size = int(size_str, 16)
        if size == 0:
            while rfile.readline(65536) not in (b"\r\n", b"\n", b""):
                pass
            break
        if len(out) + size > MAX_BODY:
            raise ValueError("body too large")
        out.extend(rfile.read(size))
        rfile.read(2)
    return bytes(out)


class StdioMCPServer:
    """Runs a stdio MCP server and serves it as HTTP on loopback (any package version works)."""

    def __init__(self, cmd: list[str], env: dict, host: str, port: int, token: str):
        self.cmd, self.env, self.host, self.port, self.token = cmd, env, host, port, token
        self.pending: dict[int, Future] = {}
        self.next_id = 1
        self.lock = threading.Lock()
        self.proc: subprocess.Popen | None = None

    def start(self) -> None:
        LOGS_DIR.mkdir(exist_ok=True)
        with (LOGS_DIR / "blender.log").open("ab") as fh:
            self.proc = subprocess.Popen(self.cmd, env=self.env, stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=fh, creationflags=NO_WINDOW)
        CHILDREN.append(self.proc)
        threading.Thread(target=self._reader, daemon=True).start()
        adapter = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args) -> None:
                pass

            def _reply(self, code: int, obj: dict | None = None, extra: dict | None = None) -> None:
                body = b"" if obj is None else json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def do_DELETE(self) -> None:
                self._reply(204)

            def do_POST(self) -> None:
                auth = self.headers.get("Authorization", "")
                if not secrets.compare_digest(auth.encode(), f"Bearer {adapter.token}".encode()):
                    return self._reply(401, {"error": "unauthorized"})
                try:
                    msg = json.loads(read_http_body(self.rfile, self.headers) or b"{}")
                    resp = adapter.send(msg)
                except ValueError:
                    return self._reply(400, {"error": "bad request body"})
                except Exception as exc:
                    return self._reply(502, {"error": str(exc)})
                if resp is None:
                    return self._reply(202)
                extra = {"Mcp-Session-Id": "stdio-session"} if msg.get("method") == "initialize" else None
                self._reply(200, resp, extra)

        server = http.server.ThreadingHTTPServer((self.host, self.port), Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        log(f"Blender: stdio->HTTP adapter on {self.host}:{self.port}")

    def _reader(self) -> None:
        assert self.proc and self.proc.stdout
        for raw in iter(self.proc.stdout.readline, b""):
            try:
                msg = json.loads(raw.decode("utf-8", "replace"))
            except ValueError:
                continue
            if "method" in msg:  # server-initiated request or notification
                continue
            fut = self.pending.pop(msg.get("id"), None)
            if fut:
                fut.set_result(msg)
        for fut in list(self.pending.values()):
            fut.set_exception(RuntimeError("Blender MCP process exited, see logs/blender.log"))
        self.pending.clear()

    def send(self, msg: dict) -> dict | None:
        assert self.proc and self.proc.stdin
        orig_id = msg.get("id")
        fut: Future | None = None
        with self.lock:
            if self.proc.poll() is not None:
                raise RuntimeError("Blender MCP process exited, see logs/blender.log")
            out = dict(msg)
            if orig_id is not None:
                out["id"] = new_id = self.next_id
                self.next_id += 1
                fut = self.pending[new_id] = Future()
            self.proc.stdin.write(json.dumps(out).encode() + b"\n")
            self.proc.stdin.flush()
        if fut is None:
            return None
        try:
            return {**fut.result(timeout=getattr(self,"response_timeout",180)), "id": orig_id}
        except FutureTimeout:
            self.pending.pop(out["id"], None)
            raise RuntimeError("MCP response timeout. Inspect editor before retrying.")


def ensure_backends(cfg: dict) -> None:
    if not cfg["auto_start_backends"]:
        return
    uvx = find_exe("uvx")
    env = os.environ.copy()
    env.setdefault("DISABLE_TELEMETRY", "true")  # both servers honour this
    for name, url in (("Blender", cfg["blender_url"]), ("Unity", cfg["unity_url"])):
        sp = urlsplit(url)
        host, port = sp.hostname or "127.0.0.1", sp.port or 80
        if port_open(host, port):
            log(f"{name} MCP already listening on {url}, reusing it")
        elif not uvx:
            log("uvx not found. Install it: winget install --id=astral-sh.uv -e")
        elif name == "Blender":
            try:
                StdioMCPServer([uvx, "mcp-for-blender"], env, host, port, cfg["token"]).start()
            except OSError as exc:
                log(f"Could not start mcp-for-blender: {exc}")
        else:
            start_child([uvx, "--from", "mcpforunityserver", "mcp-for-unity", "--transport", "http",
                         "--http-host", host, "--http-port", str(port)], env, "unity.log")
    for name, url in (("Blender", cfg["blender_url"]), ("Unity", cfg["unity_url"])):
        sp = urlsplit(url)
        for _ in range(20):
            if port_open(sp.hostname or "127.0.0.1", sp.port or 80):
                break
            time.sleep(0.5)
        info = probe_mcp(url, cfg["token"])
        other = "unity" if name == "Blender" else "blender"
        if info is None:
            log(f"[!] {name}: {url} does not answer as MCP (is the editor open? see logs/)")
        elif other in info.lower():
            log(f"[!] PORT CONFLICT: {name} URL {url} is answered by '{info}'. "
                f"Blender and Unity need different ports: edit {CONFIG_PATH}")
        else:
            log(f"{name}: ready ({info})")


# ---------------------------------------------------------------- tunnel

def copy_to_clipboard(text: str) -> bool:
    for cmd in (["clip"], ["pbcopy"], ["wl-copy"], ["xclip", "-selection", "clipboard"]):
        if shutil.which(cmd[0]):
            try:
                subprocess.run(cmd, input=text.encode("ascii"), check=True, timeout=10)
                return True
            except (OSError, subprocess.SubprocessError):
                continue
    return False


def publish(cfg: dict, base: str, permanent: bool) -> None:
    line = f"MCP-CONNECT {base}#{cfg['token']}"
    CONNECT_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONNECT_PATH.write_text(line + "\n", encoding="utf-8")
    copied = not os.environ.get("MCP_BRIDGE_NO_CLIPBOARD") and copy_to_clipboard(line)
    print("\n".join([
        "", "=" * 64, f" MCP BRIDGE {BRIDGE_VERSION} READY", "=" * 64, "", line, "",
        (" Copied to the clipboard: paste it into the agent chat (Ctrl+V)."
         if copied else " Copy the MCP-CONNECT line above into the agent chat."),
        (" This address is permanent: the same line keeps working after restarts."
         if permanent else " This address changes on every restart: paste the new line then."),
        f" Also saved to: {CONNECT_PATH}",
        " The line is a password. Never post it anywhere public.",
        " Ctrl+C stops everything.", "=" * 64, ""]), flush=True)


TUNNELS = {
    "cloudflared": (re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", re.I), False),
    "tailscale": (re.compile(r"https://[a-z0-9.-]+\.ts\.net(?::\d+)?", re.I), True),
    "ngrok": (re.compile(r"https://[a-z0-9-]+\.ngrok(?:-free)?\.(?:app|dev|io)", re.I), True),
}


def ensure_cloudflared() -> str | None:
    found = find_exe("cloudflared")
    if found or os.name != "nt":
        return found
    log("Downloading the official cloudflared.exe (about 60 MB)...")
    part = HERE / "cloudflared.exe.part"
    url = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
    try:
        with urllib.request.urlopen(url, timeout=120) as resp, part.open("wb") as out:
            shutil.copyfileobj(resp, out)
        part.replace(HERE / "cloudflared.exe")
        return str(HERE / "cloudflared.exe")
    except Exception as exc:
        log(f"Download failed: {exc}. Install manually: winget install Cloudflare.cloudflared")
        part.unlink(missing_ok=True)
        return None


def tunnel_command(cfg: dict) -> list[str] | None:
    kind, port = cfg["tunnel"], cfg["proxy_port"]
    exe = ensure_cloudflared() if kind == "cloudflared" else find_exe(kind)
    if not exe:
        log(f"[!] {kind} is not installed (see README.md, 'Permanent address').")
        return None
    if kind == "cloudflared":
        return [exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"]
    if kind == "tailscale":
        return [exe, "funnel", str(port)]
    cmd = [exe, "http", str(port), "--log", "stdout", "--log-format", "json"]
    if cfg.get("ngrok_domain"):
        cmd += ["--url", "https://" + cfg["ngrok_domain"].removeprefix("https://")]
    return cmd


class _NoTunnelRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def quick_health(url, version=BRIDGE_VERSION):
    """No credentials, clipboard contents or project data leave the host."""
    if not TUNNELS["cloudflared"][0].fullmatch(url):
        return False
    try:
        request = urllib.request.Request(url + "/health", headers={"Cache-Control":"no-cache"})
        with urllib.request.build_opener(_NoTunnelRedirect).open(request, timeout=5) as response:
            data = json.loads(response.read(2048))
            return (response.status == 200 and isinstance(data,dict) and data.get("ok") is True
                    and (version is None or data.get("version")==version))
    except (OSError, ValueError, http.client.HTTPException):
        return False


def clear_quick_connection(url=None):
    try:
        saved = CONNECT_PATH.read_text(encoding="utf8").split("#", 1)[0]
        if not saved.startswith("MCP-CONNECT "):
            return
        address = saved.split(" ", 1)[1]
        if TUNNELS["cloudflared"][0].fullmatch(address) and url in (None, address):
            CONNECT_PATH.unlink()
    except FileNotFoundError:
        pass
    except (OSError, UnicodeError):
        log("Cannot clear previous quick tunnel address")


def watch_quick_tunnel(proc, url, cancel):
    ready = None
    delay = 3
    while not cancel.is_set() and not STOPPING.is_set() and proc.poll() is None:
        ok = quick_health(url)
        if cancel.is_set() or STOPPING.is_set() or proc.poll() is not None:
            return
        if ready != ok:
            log("Public tunnel verified" if ok else "Waiting for public tunnel health")
            ready = ok
        if cancel.wait(60 if ok else delay):
            return
        delay = 3 if ok else min(30, delay * 2)


def run_tunnel(cfg: dict) -> None:
    """Keeps the tunnel alive; publishes the address each time it changes."""
    pattern, permanent = TUNNELS[cfg["tunnel"]]
    last_url, delay = None, 3
    while not STOPPING.is_set():
        cmd = tunnel_command(cfg)
        if not cmd:
            return publish(cfg, f"http://127.0.0.1:{cfg['proxy_port']}", False)
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        CHILDREN.append(proc)
        LOGS_DIR.mkdir(exist_ok=True)
        announced = False
        cancel = threading.Event()
        watcher = None
        if cfg["tunnel"]=="cloudflared":
            clear_quick_connection()
        with (LOGS_DIR / "tunnel.log").open("ab") as fh:
            for raw in iter(proc.stdout.readline, b""):
                fh.write(raw)
                fh.flush()
                line = raw.decode("utf-8", "replace").strip()
                match = None if announced else pattern.search(line)
                if match:
                    announced, delay = True, 3
                    if cfg["tunnel"]=="cloudflared":
                        last_url = match.group(0)
                        publish(cfg, last_url, False)
                        watcher=threading.Thread(target=watch_quick_tunnel,
                            args=(proc, last_url, cancel), daemon=True)
                        watcher.start()
                    elif match.group(0) != last_url:
                        last_url = match.group(0)
                        publish(cfg, last_url, permanent)
                    else:
                        log("Tunnel reconnected with the same address")
                elif "login.tailscale.com" in line or (
                        not announced and re.search(r"error|failed|ERR_NGROK", line, re.I)):
                    log(f"{cfg['tunnel']}: {line[:220]}")
        cancel.set()
        if watcher:
            watcher.join(timeout=6)
            clear_quick_connection(last_url)
        proc.wait()
        if not STOPPING.is_set():
            log(f"[!] Tunnel stopped (code {proc.returncode}), restarting in {delay} s; see logs/tunnel.log")
            STOPPING.wait(delay)
            delay = min(delay * 2, 60)


# ---------------------------------------------------------------- proxy

class BridgeHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"  # one request per connection; avoids tunnel pipelining bugs
    rpc_backends = ("blender", "unity")
    cfg: dict = DEFAULT_CONFIG

    def log_message(self, fmt: str, *args) -> None:
        pass

    def _authorized(self) -> bool:
        auth = self.headers.get("Authorization", "")
        supplied = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        supplied = supplied or self.headers.get("X-Bridge-Token", "").strip()
        return secrets.compare_digest(supplied.encode(), self.cfg["token"].encode())

    def _json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        sp = urlsplit(self.path)
        if sp.path == "/health":
            return self._json(200, {"ok": True, "version": BRIDGE_VERSION})
        if not self._authorized():
            return self._json(401, {"error": "unauthorized"})
        if sp.path == "/ping":
            return self._json(200, {"ok": True})
        if sp.path == "/rpc":
            return self._rpc({k: v[0] for k, v in parse_qs(sp.query).items()})
        self._proxy()

    def do_POST(self) -> None:
        if not self._authorized():
            return self._json(401, {"error": "unauthorized"})
        if self.command == "POST" and self.path == "/work":
            import work
            return work.serve(self, self.server.journal)
        if self.command == "POST" and self.path == "/files":
            import exchange
            return exchange.serve(self, EXCHANGE)
        self._proxy()

    do_DELETE = do_POST

    def _rpc(self, q: dict) -> None:
        """MCP over GET. Large payloads are zlib-compressed and, if needed, sent in parts:
        /rpc?up=ID&i=0&n=3&body=...   then   /rpc?backend=blender&ref=ID&z=1"""
        try:
            if "up" in q:
                i, n, chunk = int(q["i"]), int(q["n"]), q["body"]
                if not (0 <= i < n <= 500):
                    raise ValueError("bad part number")
                with UPLOADS_LOCK:
                    for key in [k for k, u in UPLOADS.items() if time.time() - u["ts"] > 600]:
                        del UPLOADS[key]
                    if len(UPLOADS) >= 16 and q["up"] not in UPLOADS:
                        raise ValueError("too many uploads")
                    up = UPLOADS.setdefault(q["up"], {"ts": time.time(), "n": n, "parts": {}})
                    up["parts"][i] = chunk
                    if sum(map(len, up["parts"].values())) > MAX_BODY:
                        del UPLOADS[q["up"]]
                        raise ValueError("upload too large")
                return self._json(200, {"ok": True})
            backend = q.get("backend", "")
            if backend not in self.rpc_backends:
                raise ValueError("backend must be " + " or ".join(self.rpc_backends))
            if "ref" in q:
                with UPLOADS_LOCK:
                    up = UPLOADS.pop(q["ref"])
                data = "".join(up["parts"][i] for i in range(up["n"]))
            else:
                data = q["body"]
            body = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
            if q.get("z") == "1":
                unzip = zlib.decompressobj()
                body = unzip.decompress(body, MAX_BODY)
                if unzip.unconsumed_tail:
                    raise ValueError("body too large")
            json.loads(body)
        except (KeyError, ValueError, zlib.error) as exc:
            return self._json(400, {"error": f"bad rpc request: {exc}"})
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {self.cfg['token']}",
            "MCP-Protocol-Version": self.headers.get("MCP-Protocol-Version", "2025-06-18"),
        }
        sid = q.get("sid") or self.headers.get("Mcp-Session-Id", "")
        if sid:
            headers["Mcp-Session-Id"] = sid
        self._forward(backend, "/mcp", body, "POST", headers)

    def _proxy(self) -> None:
        m = re.match(r"^/(blender|unity)(/.*)?$", self.path)
        if not m:
            return self._json(404, {"error": "paths: /blender/mcp /unity/mcp /rpc /ping /health"})
        try:
            body = read_http_body(self.rfile, self.headers)
        except ValueError as exc:
            return self._json(400, {"error": str(exc)})
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP_BY_HOP}
        headers.pop("Content-Length", None)
        self._forward(m.group(1), m.group(2) or "/mcp", body, self.command, headers)

    def _forward(self, backend: str, path: str, body: bytes | None, method: str, headers: dict) -> None:
        if backend=="babylon":
            import babylon_editor
            return babylon_editor.forward(self,body)
        import coordination
        default = self.cfg[f"{backend}_url"]
        run = self.headers.get("X-Bridge-Run")
        if not hasattr(self.server, "journal"):
            return self._relay(backend,path,body,method,headers,urlsplit(default))
        def active():
            return coordination.route(self.server.journal.path,run,backend,default)
        try:
            sp, target = active()
            guard = coordination.lock(backend,sp.port or 80)
            call = body and method == "POST" and json.loads(body).get("method") == "tools/call"
            if call and not guard.acquire(timeout=90):
                return self._json(409,{"code":"editor_busy","error":"Editor busy. Inspect job status."})
            try:
                if active() != (sp,target):
                    return self._json(409,{"code":"binding_changed","error":"Studio binding changed. Reconnect."})
                if sp != urlsplit(default):
                    headers = {k:v for k,v in headers.items() if k.lower() in
                               ("mcp-session-id","accept","content-type","mcp-protocol-version")}
                # Identify the original program only after the path guard accepted it.
                # The editor always receives the guarded program.
                guarded=coordination.protect(body,backend,target) if call else body
                return self._relay(backend,path,guarded,method,headers,sp,original=body)
            finally:
                if call:
                    guard.release()
        except ValueError as exc:
            return self._json(409,{"code":"run_changed" if "Unknown run" in str(exc) else "binding_guard","error":str(exc)})
        except Exception:
            return self._json(503,{"error":"Check Studio binding and editor connection"})

    def _relay(self, backend, path, body, method, headers, sp, *, original=None):
        started, sent = time.monotonic(), False
        import sessions
        receipt=None
        run=self.headers.get("X-Bridge-Run")
        if run and body:
            try:
                receipt=sessions.record(self.server.journal,run,backend,original or body)
            except ValueError as exc:
                code="session_closed" if str(exc)=="closed session" else "run_changed"
                return self._json(409,{"code":code,"error":"Session changed. Command not forwarded."})
            except sqlite3.IntegrityError:
                return self._json(409,{"code":"journal_conflict","error":"History conflict. Command not forwarded."})
            except sqlite3.Error as exc:
                key=getattr(exc,"sqlite_errorname","")
                code=("journal_busy" if key.startswith(("SQLITE_BUSY","SQLITE_LOCKED")) else
                      "journal_full" if key=="SQLITE_FULL" else
                      "journal_readonly" if key.startswith("SQLITE_READONLY") else "journal_storage")
                return self._json(409,{"code":code,"error":"Cannot record operation. Command not forwarded."})
            except Exception:
                return self._json(409,{"code":"journal_internal","error":"Studio could not prepare the operation. Command not forwarded."})
        observer = getattr(self, "observer", None)
        trace = observer.begin(self, backend, body) if observer else None
        cause = ""
        captured, complete, status_code = bytearray(), False, 0
        conn = http.client.HTTPConnection(sp.hostname or "127.0.0.1", sp.port or 80, timeout=185)
        try:
            conn.request(method, sp.path.rstrip("/") + path, body=body, headers=headers)
            resp = conn.getresponse()
            status_code = resp.status
            self.send_response(resp.status)
            sent = True
            for k, v in resp.getheaders():
                if k.lower() not in HOP_BY_HOP:
                    self.send_header(k, v)
            self.end_headers()
            # read1 forwards SSE events as soon as they arrive
            capture_limit = 2097152 if receipt else 262144
            while chunk := resp.read1(65536):
                if (trace or receipt) and len(captured) <= capture_limit:
                    captured.extend(chunk[:capture_limit + 1 - len(captured)])
                self.wfile.write(chunk)
            complete = len(captured) <= capture_limit
            if not complete: cause="large_response"
            log(f"{backend:7} {method:6} -> {resp.status} ({int((time.monotonic() - started) * 1000)} ms)")
        except (BrokenPipeError, ConnectionResetError):
            cause="connection_reset"
        except Exception as exc:
            cause="timeout" if isinstance(exc, TimeoutError) else "transport"
            log(f"Proxy error ({backend}): {exc}")
            if not sent:
                self._json(502, {"error": f"{backend} is unreachable: {exc}"})
        finally:
            conn.close()
            if receipt:
                try:
                    sessions.settle(self.server.journal, receipt, captured, status_code, complete,cause)
                except Exception:
                    log("Could not confirm operation receipt")
            if trace:
                observer.finish(trace, captured[:262145], status_code, time.monotonic()-started, complete and len(captured)<=262144)


class BridgeServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"  # on Windows reuse lets two processes share a port
    daemon_threads = True


def cleanup() -> None:
    STOPPING.set()
    for proc in CHILDREN:
        if proc.poll() is None:
            proc.terminate()
    time.sleep(0.5)
    for proc in CHILDREN:
        if proc.poll() is None:
            proc.kill()


def main() -> None:
    import exchange
    exchange.prepare(EXCHANGE)
    print("Exchange:", EXCHANGE)
    ap = argparse.ArgumentParser(description="MCP Bridge for Blender and Unity")
    ap.add_argument("--tunnel", choices=["cloudflared", "tailscale", "ngrok", "none"],
                    help="choose the tunnel (remembered)")
    ap.add_argument("--ngrok-domain", help="your ngrok dev domain (remembered)")
    ap.add_argument("--new-token", action="store_true", help="revoke the old token")
    ap.add_argument("--no-autostart", action="store_true", help="do not start the MCP servers")
    ap.add_argument("--configure", action="store_true", help="save the settings and exit")
    args = ap.parse_args()

    cfg = load_config(args.new_token)
    if args.tunnel:
        cfg["tunnel"] = args.tunnel
    if args.ngrok_domain is not None:
        cfg["ngrok_domain"] = args.ngrok_domain
    save_config(cfg)
    if args.configure:
        return log(f"Saved: {CONFIG_PATH}")
    if args.no_autostart:
        cfg["auto_start_backends"] = False

    BridgeHandler.cfg = cfg
    if cfg.get("babylon_mode") in ("read","edit"):
        BridgeHandler.rpc_backends=("blender","unity","babylon")
    try:
        server = BridgeServer((cfg["proxy_host"], cfg["proxy_port"]), BridgeHandler)
    except OSError as exc:
        sys.exit(f"Port {cfg['proxy_port']} is busy ({exc}). Close the old bridge window.")

    import work
    server.journal = work.Journal(EXCHANGE.parent / "projects.sqlite3")

    def stop(*_) -> None:
        cleanup()
        sys.exit(0)

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        ensure_backends(cfg)
        if cfg["tunnel"] == "none":
            publish(cfg, f"http://127.0.0.1:{cfg['proxy_port']}", True)
        else:
            threading.Thread(target=run_tunnel, args=(cfg,), daemon=True).start()
        while not STOPPING.is_set():
            time.sleep(1)
    finally:
        cleanup()


if __name__ == "__main__":
    main()

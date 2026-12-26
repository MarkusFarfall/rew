"""Authenticated, resumable file exchange. No arbitrary filesystem paths."""
import hashlib
import os
import re
import threading
import urllib.request
from pathlib import Path

CHUNK = 4 * 1024**2
LIMIT = 8 * 1024**3
LOCK = threading.Lock()


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(CHUNK):
            h.update(block)
    return h.hexdigest()


def serve(handler, root):
    try:
        h = handler.headers
        size = int(h.get("Content-Length", "0"))
        offset = int(h.get("X-Offset", "0"))
        name = h.get("X-File", "")
        action = h.get("X-Action")
        if not (0 <= size <= CHUNK and 0 <= offset <= LIMIT):
            raise ValueError("invalid range")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}\.[a-zA-Z0-9]{1,12}", name):
            raise ValueError("use a simple filename with extension")
        if re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", name.split(".")[0]):
            raise ValueError("reserved name")
        handler.connection.settimeout(90)
        data = handler.rfile.read(size)
        if len(data) != size:
            raise ValueError("incomplete chunk")
        with LOCK:
            root.mkdir(parents=True, exist_ok=True)
            path = root / name
            part = root / (name + ".partial~")
            for p in (path, part):
                if p.is_symlink() or p.resolve().parent != root.resolve() or (p.exists() and
                        (not p.is_file() or p.stat().st_nlink != 1)):
                    raise ValueError("invalid target")
            if action in ("stat", "read"):
                length = path.stat().st_size
                if length > LIMIT:
                    raise ValueError("file exceeds 8 GiB")
                if action == "stat":
                    return handler._json(200, dict(size=length, sha=digest(path)))
                with path.open("rb") as stream:
                    stream.seek(offset)
                    block = stream.read(CHUNK)
                info = None
            else:
                sha = name.split(".")[0]
                if not re.fullmatch("[a-f0-9]{64}", sha):
                    raise ValueError("upload requires content ID")
                length = part.stat().st_size if part.exists() else 0
                if path.exists():
                    if digest(path) != sha:
                        raise ValueError("name conflict")
                    info = dict(done=True, path=str(path), offset=path.stat().st_size)
                elif action == "begin":
                    info = dict(offset=length)
                elif action == "put" and offset == length and length + size <= LIMIT:
                    if sum(f.stat().st_size for f in root.iterdir() if f.is_file()) + size > 16 * 1024**3:
                        raise ValueError("exchange full")
                    with part.open("ab") as stream:
                        stream.write(data)
                    info = dict(offset=length + size)
                elif action == "finish" and offset == length:
                    if digest(part) != sha:
                        part.unlink()
                        raise ValueError("checksum mismatch, retry")
                    os.link(part, path)
                    part.unlink()
                    info = dict(done=True, path=str(path), offset=length)
                else:
                    raise ValueError("invalid operation or offset")
    except (ValueError, OSError) as exc:
        return handler._json(400, {"error": str(exc)})
    if info is not None:
        return handler._json(200, info)
    handler.send_response(200)
    handler.send_header("Content-Length", str(len(block)))
    handler.end_headers()
    handler.wfile.write(block)


def transfer(base, token, args, redirect):
    import json
    if len(args) == 1 and args[0] == "folder":
        return print("Use %APPDATA%\\mcp-bridge\\exchange on the Windows PC")
    if len(args) not in (2, 3) or args[0] not in ("put", "get"):
        raise ValueError("file put LOCAL | file get NAME [LOCAL]")
    upload = args[0] == "put"
    local = Path(args[-1])
    if upload:
        if local.stat().st_size > LIMIT:
            raise ValueError("file exceeds 8 GiB")
        sha = digest(local)
        name = sha + (local.suffix or ".bin")
    else:
        name = args[1]
        if local.exists():
            raise ValueError("destination exists")

    def request(action, offset=0, data=b""):
        req = urllib.request.Request(base.rstrip("/") + "/files", data=data, headers={
            "Authorization": "Bearer " + token, "Content-Type": "application/octet-stream",
            "X-File": name, "X-Action": action, "X-Offset": str(offset)})
        try:
            with urllib.request.build_opener(redirect()).open(req, timeout=180) as response:
                raw = response.read(CHUNK + 1)
        except urllib.error.HTTPError as error:
            raise ValueError(f"HTTP {error.code}, requires bridge 6.5: " +
                             error.read(256).decode(errors="replace")) from None
        return raw if action == "read" else json.loads(raw)

    if upload:
        status = request("begin")
        offset = status["offset"]
        if not status.get("done"):
            with local.open("rb") as stream:
                stream.seek(offset)
                while block := stream.read(CHUNK):
                    offset = request("put", offset, block)["offset"]
            if offset == 0:
                request("put")
            status = request("finish", offset)
        print(status["path"], sha)
    else:
        status = request("stat")
        sha = status["sha"]
        if not re.fullmatch("[a-f0-9]{64}", sha) or not 0 <= status["size"] <= LIMIT:
            raise ValueError("invalid metadata")
        part = local.with_name(local.name + "." + sha + ".partial")
        if part.is_symlink() or (part.exists() and part.stat().st_nlink != 1):
            raise ValueError("invalid temporary file")
        with part.open("ab") as stream:
            while stream.tell() < status["size"]:
                block = request("read", stream.tell())
                if not block or len(block) > min(CHUNK, status["size"] - stream.tell()):
                    raise ValueError("unexpected chunk size")
                stream.write(block)
        if digest(part) != sha:
            part.unlink()
            raise ValueError("checksum mismatch, retry")
        os.link(part, local)
        part.unlink()
        print(local, sha)

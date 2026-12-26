"""Authenticated, resumable file exchange. No arbitrary filesystem paths."""
import hashlib
import os
import re
import threading
import urllib.request
from urllib.parse import quote, unquote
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


FOLDERS = ("references","assets","exports","renders")


def prepare(root):
    for directory in [root] + [root / f for f in FOLDERS]:
        ensure_directory(directory)


def ensure_directory(root):
    root.mkdir(exist_ok=True)
    if root.is_symlink() or root.resolve() != root.absolute():
        raise ValueError("exchange must be a real directory")


def valid(name):
    return (re.fullmatch(r"[\w-][\w .()-]{0,139}\.[a-zA-Z0-9]{1,12}", name)
            and not re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", name.split(".")[0].rstrip()))


def serve(handler, root):
    try:
        h = handler.headers
        size = int(h.get("Content-Length", "0"))
        offset = int(h.get("X-Offset", "0"))
        name = h.get("X-File", "")
        action = h.get("X-Action")
        if not (0 <= size <= CHUNK and 0 <= offset <= LIMIT):
            raise ValueError("invalid range")
        prepare(root)
        base = root
        directories = [root] + [root / f for f in FOLDERS]
        if action == "review":
            import frame_review, json
            if not 0 < size <= 16384:
                raise ValueError("Invalid image list")
            handler.connection.settimeout(30)
            return handler._json(200,frame_review.review(base,json.loads(handler.rfile.read(size))))
        if action == "list":
            with LOCK:
                names = sorted(f.relative_to(root).as_posix() for directory in directories for f in directory.iterdir() if valid(f.name)
                               and f.is_file() and not f.is_symlink() and f.stat().st_nlink == 1)
                entries = []
                for item in names[offset:offset+250]:
                    stat = (root / item).stat()
                    entries.append(dict(name=item, bytes=stat.st_size, modified=stat.st_mtime))
            return handler._json(200, dict(folder=str(root), files=entries, total=len(names)))
        name = unquote(name)
        if "/" in name:
            folder, name = name.split("/",1)
            if folder not in FOLDERS:
                raise ValueError("invalid folder")
            root = base / folder
        if not valid(name):
            raise ValueError("use a simple filename with extension")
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
            if action in ("stat", "read", "preview"):
                length = path.stat().st_size
                if length > LIMIT:
                    raise ValueError("file exceeds 8 GiB")
                if action == "preview":
                    with path.open("rb") as stream:
                        data = stream.read(65537)
                    return handler._json(200, dict(text=data[:65536].decode("utf-8-sig", "replace"),
                                                   truncated=len(data) > 65536))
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
                    if sum(f.stat().st_size for directory in directories for f in directory.iterdir() if f.is_file() and not f.is_symlink()) + size > 16 * 1024**3:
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


def resilient_transfer(base, token, args, redirect):
    import time
    from http.client import IncompleteRead
    for delay in (0, 1, 3, 6):
        time.sleep(delay)
        try:
            return transfer(base,token,args,redirect)
        except (ConnectionError, TimeoutError, urllib.error.URLError, IncompleteRead):
            if delay == 6:
                raise ValueError("Connection lost. Repeat file command to resume.") from None


def transfer(base, token, args, redirect):
    import json
    browse = args in (["folder"], ["list"])
    review = args[:1]==["review"] and 3<=len(args)<=14
    if not browse and not review and not (len(args) == 2 and args[0] in ("put", "get", "view", "stat")
                           or len(args) == 3 and args[0] == "get"):
        raise ValueError("file folder | list | view NAME | put LOCAL | get NAME [LOCAL]")
    upload = args[0] == "put"
    local = Path(args[-1]) if upload or len(args)==3 else Path(args[-1]).name
    local = Path(local)
    if upload:
        if local.stat().st_size > LIMIT:
            raise ValueError("file exceeds 8 GiB")
        sha = digest(local)
        name = sha + (local.suffix or ".bin")
    else:
        name = "" if browse or review else args[1]
        if args[0]=="get" and local.is_symlink():
            raise ValueError("invalid destination")

    def request(action, offset=0, data=b""):
        req = urllib.request.Request(base.rstrip("/") + "/files", data=data, headers={
            "Authorization": "Bearer " + token, "Content-Type": "application/octet-stream",
            "X-File": quote(name, safe=""), "X-Action": action, "X-Offset": str(offset)})
        try:
            with urllib.request.build_opener(redirect()).open(req, timeout=180) as response:
                raw = response.read(CHUNK + 1)
        except urllib.error.HTTPError as error:
            if error.code in (502,503,504,524):
                raise ConnectionError() from None
            raise ValueError(f"HTTP {error.code}, use bridge 7.0: " +
                             error.read(256).decode(errors="replace")) from None
        return raw if action == "read" else json.loads(raw)

    if review:
        import base64
        output=Path(args[1])
        if output.suffix.lower() not in (".jpg",".jpeg"):
            raise ValueError("file review OUT.jpg renders/a.png [renders/b.jpg ...]")
        result=request("review",data=json.dumps(args[2:],ensure_ascii=False).encode())
        data=base64.b64decode(result["jpeg"],validate=True)
        sha=hashlib.sha256(data).hexdigest()
        if output.exists() and output.is_file() and not output.is_symlink() and digest(output)!=sha:
            output=output.with_name(output.stem+"-"+sha[:12]+output.suffix)
        if output.is_symlink() or (output.exists() and (not output.is_file() or digest(output)!=sha)):
            raise ValueError("Sheet destination occupied, choose a fresh local path")
        if not output.parent.is_dir():
            raise ValueError("Create the local output directory before file review")
        if not output.exists():
            with output.open("xb") as f: f.write(data)
        return print(json.dumps(dict(sheet=str(output.resolve()),sha256=sha,frames=result["frames"]),ensure_ascii=False))
    if browse:
        page = request("list")
        if args[0] == "folder":
            return print(page["folder"])
        print(json.dumps(page, ensure_ascii=False))
        cursor = len(page["files"])
        while page["files"] and cursor < page["total"]:
            page = request("list", cursor)
            cursor += len(page["files"])
            print(json.dumps(page, ensure_ascii=False))
        return
    if args[0] == "stat":
        return print(json.dumps(request("stat")))
    if args[0] == "view":
        return print(json.dumps(request("preview"), ensure_ascii=False))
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
        return status["path"]
    else:
        status = request("stat")
        sha = status["sha"]
        if not re.fullmatch("[a-f0-9]{64}", sha) or not 0 <= status["size"] <= LIMIT:
            raise ValueError("invalid metadata")
        if local.exists():
            if local.is_file() and not local.is_symlink() and local.stat().st_size==status["size"] and digest(local)==sha:
                return print(local,sha,"cached")
            if local.suffix.lower() not in (".png",".jpg",".jpeg",".webp") or not local.is_file():
                raise ValueError("Destination differs from remote file. Choose a new local path.")
            local=local.with_name(local.stem+"-"+sha[:12]+local.suffix)
            if local.is_symlink():raise ValueError("invalid destination")
            print("New frame. Open this path:",local,flush=True)
            if local.exists():
                if local.is_file() and digest(local)==sha:return print(local,sha,"cached")
                raise ValueError("Version path occupied. Choose another destination.")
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

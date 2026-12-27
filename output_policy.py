"""Editor PC output preferences. Only the local Studio UI may change these."""
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import tempfile

MODES = ("auto", "studio", "custom")
PREFS = "output-settings.json"


def directory(root, value):
    path = Path(value)
    if os.name == "nt":
        import ctypes
        if not re.fullmatch("[A-Za-z]:", path.drive) or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in (2, 3):
            raise ValueError("Выберите локальный диск")
    if not path.is_absolute() or not path.is_dir() or path.resolve() != path.absolute():
        raise ValueError("Папка недоступна или содержит ссылку")
    if path == root or path.is_relative_to(root / "exchange") or path.is_relative_to(root / "logs"):
        raise ValueError("Выберите отдельную папку вне обменника и журналов")
    return path


def read(root):
    path = root / PREFS
    try:
        data = json.loads(path.read_text("utf8"))
        if data.get("mode") not in MODES or not isinstance(data.get("custom"), str):
            raise ValueError()
        return data
    except FileNotFoundError:
        return dict(mode="auto", custom="")
    except (OSError, ValueError, AttributeError):
        return dict(mode="invalid", custom="")


def status(root):
    prefs = read(root)
    mode = prefs["mode"]
    base = prefs["custom"] if mode == "custom" else str(root / "Projects")
    result = dict(mode=mode, base=base, custom=prefs["custom"])
    try:
        if mode not in MODES:
            raise ValueError()
        directory(root, base)
        result["free"] = shutil.disk_usage(base).free
    except (ValueError, OSError, RuntimeError):
        result["error"] = "Папка недоступна. Подключите диск или выберите другое расположение."
    return result


def save(root, mode, custom=None):
    if mode not in MODES:
        raise ValueError("Неизвестный режим")
    choice = read(root)["custom"] if custom is None else custom
    try:
        if mode == "custom":
            folder = directory(root, choice)
            with tempfile.TemporaryFile(dir=folder):
                pass
        else:
            (root / "Projects").mkdir(exist_ok=True)
            directory(root, str(root / "Projects"))
        tmp = root / (".settings-" + secrets.token_hex(8))
        try:
            tmp.write_text(json.dumps(dict(mode=mode, custom=choice)), encoding="utf8")
            tmp.replace(root / PREFS)
        finally:
            tmp.unlink(missing_ok=True)
    except OSError:
        raise ValueError("Не удалось записать настройки. Проверьте права на папку и место на диске.")
    return status(root)


def outputs(root, task, prepare=False):
    if not isinstance(task,str) or not re.fullmatch(r"[\w-]{1,80}", task) or re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d",task):
        raise ValueError("Invalid task ID")
    if not (root / PREFS).exists():
        (root / "Projects").mkdir(exist_ok=True)
    settings = status(root)
    dest = Path(settings["base"]) / task
    ok = not settings.get("error")
    if ok and (dest.is_symlink() or dest.resolve() != dest.absolute() or (dest.exists() and not dest.is_dir())):
        ok = False
    folders={f:f+"/"+task for f in ("renders","exports","assets","references")}
    if ok and prepare:
        import exchange
        exchange.prepare(root/"exchange")
        for relative in folders.values():
            exchange.ensure_directory(root/"exchange"/relative)
        try:
            dest.mkdir(exist_ok=True)
            directory(root,dest)
            with tempfile.TemporaryFile(dir=dest):
                pass
        except (ValueError,OSError,RuntimeError):
            ok=False
    return dict(mode=settings["mode"], task_folders=folders, project=str(dest) if ok else None,
                exchange=str(root / "exchange"), free_bytes=settings.get("free"),
                note="Write standalone deliverables directly to project on the editor PC. For finished exchange exports use deliver exports/file.ext. Keep runtime dependencies within the editor project."
                if ok else "Destination unavailable. Do not silently substitute another disk. Continue independent work and report this.")



def deliver(root,task,name):
    import exchange
    if not isinstance(name,str) or not isinstance(task,str) or not re.fullmatch(r"[\w-]{1,80}",task):
        raise ValueError("Invalid task export")
    if name not in ("exports/"+name.split("/")[-1],"exports/"+task+"/"+name.split("/")[-1]) or not exchange.valid(name.split("/")[-1]):
        raise ValueError("Expected exports/filename.ext")
    src=exchange.exchange_path(root/"exchange",name)
    if src.suffix.lower() not in (".blend",".fbx",".glb",".gltf",".obj",".usd",".usdz",".stl",".png",".jpg",".jpeg",".webp",".exr",".mp4",".webm",".wav",".zip",".txt",".md",".pdf"):
        raise ValueError("Unsupported export format")
    if not src.is_file() or src.resolve()!=src.absolute() or src.stat().st_nlink!=1:
        raise ValueError("Missing or linked export")
    info=outputs(root,task,True)
    if not info["project"]: raise ValueError(info["note"])
    dest=Path(info["project"])/src.name
    if dest.exists() or dest.is_symlink():raise ValueError("Choose a fresh versioned export name")
    if src.stat().st_size+16777216>info["free_bytes"]:raise ValueError("Insufficient space")
    tmp=dest.with_name(".transfer-"+secrets.token_hex(14))
    try:
        with tmp.open("xb") as out,src.open("rb") as stream:
            shutil.copyfileobj(stream,out,1048576)
        digest=exchange.digest(tmp)
        if exchange.digest(src)!=digest: raise ValueError("Export changed during transfer")
        if os.name=="nt":tmp.rename(dest)
        else:os.link(tmp,dest)
        return dict(path=str(dest),sha256=digest)
    finally:
        tmp.unlink(missing_ok=True)

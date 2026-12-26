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


def outputs(root, task):
    if not isinstance(task,str) or not re.fullmatch(r"[\w-]{1,80}", task) or re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d",task):
        raise ValueError("Invalid task ID")
    if not (root / PREFS).exists():
        (root / "Projects").mkdir(exist_ok=True)
    settings = status(root)
    dest = Path(settings["base"]) / task
    ok = not settings.get("error")
    if ok and (dest.is_symlink() or dest.resolve() != dest.absolute() or (dest.exists() and not dest.is_dir())):
        ok = False
    return dict(mode=settings["mode"], project=str(dest) if ok else None,
                exchange=str(root / "exchange"), free_bytes=settings.get("free"),
                note="Use mode rules in AGENT.md. Keep runtime dependencies within the editor project."
                if ok else "Destination unavailable. Do not silently substitute another disk. Continue independent work and report this.")


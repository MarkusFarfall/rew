"""Resolve task outputs only on this computer. Never launch project files."""
from pathlib import Path
import os, re, threading, time, subprocess, secrets, ctypes

jobs = {}


def local(path):
    if not re.match(r"^[A-Za-z]:[\\/]", path) or ":" in path[2:] or "\0" in path:
        return False
    return ctypes.windll.kernel32.GetDriveTypeW(path[0]+":\\") in (2, 3)


def present(path):
    try:
        return local(str(path)) and path.exists() and path.absolute() == path.resolve()
    except (ValueError, RuntimeError, OSError):
        return False


def reveal(name):
    path = Path(name)
    if not present(path):
        raise ValueError("Файл перемещён или диск недоступен")
    subprocess.Popen([str(Path(os.environ["SystemRoot"])/"explorer.exe"), "/select,", str(path)])


def find(names, workspace, parent, task=None):
    import output_policy
    bases=[]
    settings=output_policy.status(workspace)
    if not settings.get("error"):
        base=Path(settings["base"])
        if task and re.fullmatch(r"[\w-]{1,80}",task):bases.append(base/task)
        bases.append(base)
    results = [[] for _ in names]
    wanted = {}
    for i, name in enumerate(names):
        p = Path(name)
        if present(p):
            results[i].append(str(p))
        elif not p.anchor and p.name and ".." not in p.parts:
            for base in dict.fromkeys([*bases,workspace/"exchange",workspace/"Projects",workspace]):
                if present(base / p):
                    results[i].append(str(base / p))
        if p.name and not results[i]:
            wanted.setdefault(p.name.casefold(), []).append(i)
    partial = False
    if parent and wanted:
        base = Path(parent)
        if not present(base) or not base.is_dir():
            raise ValueError("Выберите локальную папку без ссылок")
        deadline = time.monotonic() + 35
        def skipped(_):
            nonlocal partial
            partial = True
        for root, dirs, files in os.walk(base, onerror=skipped):
            if time.monotonic() > deadline:
                partial = True
                break
            dirs[:] = [n for n in dirs if not (Path(root)/n).is_junction() and not (Path(root)/n).is_symlink()]
            for n in [Path(root).name, *files]:
                for i in wanted.get(n.casefold(), ()):
                    path = Path(root) if n == Path(root).name else Path(root)/n
                    if len(results[i]) >= 10:
                        partial = True
                    elif present(path):
                        results[i].append(str(path))
    return dict(matches=results, partial=partial, parent=parent)


def lookup(q, workspace):
    now = time.monotonic()
    for key, (started, _) in list(jobs.items()):
        if now-started > 120:
            jobs.pop(key)
    if q.get("job"):
        key = q["job"]
        if key not in jobs:
            raise ValueError("Поиск завершён. Повторите запрос.")
        return jobs[key][1] or dict(job=key)
    key = secrets.token_hex(12)
    jobs[key] = (now, None)
    def search():
        try:
            result = find(q["names"], workspace, q.get("parent"), q.get("task"))
        except Exception:
            result = dict(error="Не удалось проверить пути. Выберите доступную локальную папку.")
        jobs[key] = (now, result)
    threading.Thread(target=search, daemon=True).start()
    return dict(job=key)

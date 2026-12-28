"""Local-only discovery and explicit switching. No project data is sent to MCP."""
import hashlib
import tempfile
import json
import os
import sqlite3
import time
import secrets
from contextlib import closing
from pathlib import Path

DB = "projects.sqlite3"


def local(folder):
    p = Path(folder)
    if not p.is_absolute() or str(p).startswith("\\\\") or p.resolve() != p.absolute():
        raise ValueError("Выберите локальную папку без ссылок")
    return p


def check_db(folder, verify=False):
    p = local(folder) / DB
    if not p.is_file() or p.is_symlink() or p.resolve() != p:
        raise ValueError("Нет базы projects.sqlite3")
    for suffix in ("-wal", "-shm", "-journal"):
        local(str(p) + suffix)
    with closing(sqlite3.connect(p.as_uri()+"?mode=ro", uri=True, timeout=1)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='revisions'").fetchone():
            raise ValueError("Нет журнала Studio")
        if verify and db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("База не прошла проверку")
        count, stamp = db.execute("SELECT count(distinct project),max(ts) FROM revisions").fetchone()
        row = db.execute("SELECT body,rev,state FROM revisions ORDER BY ts DESC LIMIT 1").fetchone()
    title = ""
    if row:
        title = str(json.loads(row[0]).get("task", ""))[:100]
    return dict(path=str(p.parent), count=count, modified=(stamp or 0)//10**6, title=title,
                backup=p.parent.name.startswith("Workspace-backup") or p.parent.parent.name=="StudioHistory")


def write_file(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(".tmp-"+secrets.token_hex(6))
    with pending.open("x", encoding="utf8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    pending.replace(path)


def remembered(config):
    try:
        paths = json.loads((config/"workspaces.json").read_text("utf8"))
        return [Path(p) for p in paths[:16] if isinstance(p,str)] if isinstance(paths,list) else []
    except (OSError,ValueError):
        return []


def remember(config, root):
    try:
        prior = remembered(config)
        choices = list(dict.fromkeys([root, *prior]))[:16]
        if choices != prior:
            write_file(config/"workspaces.json", json.dumps([str(p) for p in choices]))
    except OSError:
        pass


def discover(root, default, home, config, parent=None):
    """Only direct locations and known Studio layouts. Never crawl a drive."""
    result = {}
    seen = set()
    def add(folder):
        try:
            if folder in seen or folder == root:
                return
            seen.add(folder)
            info = check_db(folder)
            if info["count"]:
                result[folder] = info
        except (ValueError, OSError, sqlite3.Error, TypeError, AttributeError):
            pass

    def children(base):
        try:
            for n,p in enumerate(local(base).iterdir()):
                if n >= 256:
                    break
                yield p
        except (OSError, ValueError):
            return

    def inspect(base):
        add(base)
        add(base/"Workspace")
        add(base/"Workspace-backup")
        add(base/"Bridge Studio"/"Workspace")
        add(base/"Bridge Studio Data"/"Workspace")
        pointer=base/"workspace.path"
        try:
            if local(pointer).is_file() and pointer.stat().st_size < 4096:
                add(Path(pointer.read_text("utf8").strip()))
        except (ValueError,OSError):
            pass
        for backup in children(base/"StudioHistory"):
            add(backup)

    if parent:
        base=local(parent)
        inspect(base)
        for child in children(base):
            inspect(child)
    else:
        for folder in [default, root, *remembered(config)]:
            inspect(folder.parent)
            add(folder)
        inspect(home)
        if not os.getenv("STUDIO_ISOLATED"):
            import getpass
            inspect(Path(os.environ["LOCALAPPDATA"])/"com.markusfarfall.bridge-studio")
            inspect(home.parent/"Bridge Studio Data"/getpass.getuser())
            inspect(home.parent)
            for base in {home.parent, root.parent, home.parent.parent}:
                for child in children(base):
                    if child.name.lower().startswith(("bridge studio","bridge-studio","studio-")):
                        inspect(child)
    return sorted(result.values(),key=lambda x:x["modified"],reverse=True)[:30]


def clone_history(root, destination):
    destination.mkdir(parents=True,exist_ok=False)
    with closing(sqlite3.connect((root/DB).as_uri()+"?mode=ro",uri=True,timeout=2)) as src:
        with closing(sqlite3.connect(destination/DB)) as dst:
            deadline = time.monotonic()+25
            def progress(status,remaining,total):
                if time.monotonic()>deadline:
                    raise ValueError("База занята. Закройте другие экземпляры Studio.")
            src.backup(dst,pages=256,progress=progress)
            # Keep snapshots self-contained. Read-only discovery of a WAL database
            # otherwise leaves sidecars that would block the next atomic replacement.
            if dst.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
                raise ValueError("Не удалось завершить копирование истории")
    check_db(destination, True)


def snapshot(root):
    if not (root/DB).is_file() or not check_db(root)["count"]:
        return
    archive=local(root.parent/"StudioHistory")
    # One verified pre-update snapshot per workspace, even for sibling workspaces.
    suffix=hashlib.sha256(os.fsencode(os.path.normcase(str(root.resolve())))).hexdigest()[:16]
    primary=local(archive/("before-update-"+suffix))
    alternate=local(archive/(primary.name+"-recovery"))
    destination=alternate if alternate.exists() else primary
    destination.mkdir(parents=True, exist_ok=True)
    target=local(destination/DB)
    if any(Path(str(target)+ext).exists() for ext in ("-wal","-shm","-journal")):
        raise ValueError("Закройте открытую резервную копию истории")
    with tempfile.TemporaryDirectory(dir=archive) as folder:
        staged=Path(folder)/"verified"
        clone_history(root,staged)
        # A failed copy or validation leaves the last working backup in place.
        try:
            os.replace(staged/DB,target)
        except PermissionError:
            # Older Windows snapshots may retain an inaccessible temporary ACL.
            # Publish the already verified directory without touching the old DB.
            if destination != primary or alternate.exists():
                raise
            staged.rename(alternate)
            destination=alternate
    return destination


def switch(current, default, config, folder):
    target=local(folder)
    if target==current:
        raise ValueError("Эта папка уже открыта")
    info=check_db(target,True)
    if not info["count"]:
        raise ValueError("В выбранной папке нет работ")
    if info["backup"]:
        # Never activate the only backup directly. Keep separate file trees intact.
        dest=local(default.parent/("Recovered-"+secrets.token_hex(5))/"Workspace")
        if target.parent.name=="StudioHistory":
            clone_history(target,dest)
        else:
            dest.parent.mkdir(parents=True,exist_ok=False)
            try:
                from . import studio_storage as storage
            except ImportError:
                import studio_storage as storage
            storage.inventory(target)
            import shutil
            shutil.copytree(target,dest)
            check_db(dest,True)
        target=dest
    for name in ("Projects","exchange","logs"):
        local(target/name)
    if not os.access(target,os.W_OK):
        raise ValueError("Папка доступна только для чтения")
    remember(config,current)
    write_file(default.parent/"workspace.path",str(target))
    remember(config,target)
    return str(target)

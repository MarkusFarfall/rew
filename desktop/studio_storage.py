"""Private desktop storage. Only switch workspaces after a verified copy."""

import os
import shutil
import sqlite3
import time
import tempfile
from contextlib import closing
from pathlib import Path
import hashlib


def inventory(root):
    root = Path(root)
    if root.resolve() != root.absolute():
        raise ValueError("Нельзя переносить данные через ссылку")

    def check(p):
        if (
            p.is_symlink()
            or getattr(p, "is_junction", lambda: False)()
            or p.resolve() != p.absolute()
        ):
            raise ValueError("В рабочей папке обнаружена ссылка. Проверьте " + p.name)

    files = {}

    def fail(e):
        raise e

    for folder, dirs, names in os.walk(root, onerror=fail):
        for d in dirs:
            check(Path(folder) / d)
        for f in names:
            src = Path(folder) / f
            check(src)
            if not src.is_file():
                raise ValueError("Необычный тип файла")
            st = src.stat()
            files[src.relative_to(root)] = (st.st_size, st.st_mtime_ns)
    return files


def plan(root, parent):
    path = Path(parent)
    if (
        not path.is_absolute()
        or not path.is_dir()
        or str(path).startswith("\\\\")
        or path.resolve() != path.absolute()
    ):
        raise ValueError("Выберите локальную папку без ссылок")
    dest = path / "Bridge Studio Data" / "Workspace"
    if (
        dest.parent.exists()
        or dest.parent.is_symlink()
        or dest.parent.resolve() != dest.parent
        or dest.is_relative_to(root)
        or root.is_relative_to(dest)
    ):
        raise ValueError(
            "Выберите другую папку вне Workspace, без существующего каталога Bridge Studio Data"
        )
    files = inventory(root)
    needed = sum(s for s, _ in files.values())
    free = shutil.disk_usage(path).free
    if free < needed + 32 * 1024**2:
        raise ValueError("На выбранном диске недостаточно места для копии")
    return dict(target=str(dest), size=needed, free=free, files=len(files))


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").digest()


def relocate(root, parent, pointer):
    dest = Path(plan(root, parent)["target"])
    before = inventory(root)
    pointer.parent.mkdir(parents=True, exist_ok=True)
    # Sibling staging avoids a cross-volume rename. The old tree is never deleted.
    with tempfile.TemporaryDirectory(dir=parent, prefix=".bridge-stage-") as tmp:
        stage = Path(tmp) / "data" / "Workspace"
        stage.mkdir(parents=True)
        for rel in before:
            src = root / rel
            out = stage / rel
            if str(rel) in (
                "projects.sqlite3-shm",
                "projects.sqlite3-wal",
                "projects.sqlite3-journal",
            ):
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            if str(rel) == "projects.sqlite3":
                with (
                    closing(sqlite3.connect(src.as_uri() + "?mode=ro", uri=True)) as a,
                    closing(sqlite3.connect(out)) as b,
                ):
                    a.backup(b)
                    if b.execute("pragma integrity_check").fetchone() != ("ok",):
                        raise ValueError("Не удалось проверить журнал")
            else:
                shutil.copy2(src, out)
                if checksum(src) != checksum(out):
                    raise ValueError("Не совпала контрольная сумма " + rel.name)
        if inventory(root) != before:
            raise ValueError(
                "Во время переноса файлы изменились. Повторите после остановки записи."
            )
        if dest.parent.exists():
            raise ValueError("Папка уже занята")
        stage.parent.rename(dest.parent)
    pending = pointer.with_suffix(".tmp-" + os.urandom(5).hex())
    try:
        with pending.open("x", encoding="utf-8") as f:
            f.write(str(dest))
            f.flush()
            os.fsync(f.fileno())
        pending.replace(pointer)
    finally:
        pending.unlink(missing_ok=True)
    return str(dest)


def runtime(root):
    # Private caches are siblings, outside file exchange and SQLite backups.
    root = Path(root)
    cache = root.parent / "StudioCache"
    cache.mkdir(exist_ok=True)
    if cache.resolve() != cache.absolute():
        raise ValueError("Недопустимый путь кеша")
    temp = cache / "temp"
    temp.mkdir(exist_ok=True)
    if temp.resolve() != temp.absolute():
        raise ValueError("Недопустимый путь временных файлов")
    os.environ.update(
        TEMP=str(temp),
        TMP=str(temp),
        TMPDIR=str(temp),
        UV_CACHE_DIR=str(cache / "uv"),
        UV_PYTHON_INSTALL_DIR=str(cache / "python"),
        PIP_CACHE_DIR=str(cache / "pip"),
        XDG_CACHE_HOME=str(cache / "xdg"),
    )
    tempfile.tempdir = str(temp)

"""Public Studio releases. No gh, tokens or remote commands."""

from pathlib import Path
import hashlib
import secrets
import os
import json
import re
import shutil
import tempfile
import threading
import time
import urllib.request
import urllib.error
import zipfile
import socket
import ssl
import errno
import http.client

CURRENT = "6.3.0"
REPO = "MarkusFarfall/rew"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
CAP = 300 * 1024**2


def version(v):
    if not isinstance(v, str) or not re.fullmatch(r"\d{1,5}\.\d{1,5}\.\d{1,5}", v):
        raise ValueError("Неизвестный формат версии Studio")
    return tuple(map(int, v.split(".")))


def fetch(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": "BridgeStudio/" + CURRENT})
    return urllib.request.urlopen(req, timeout=timeout)


MANIFEST = f"https://github.com/{REPO}/releases/latest/download/studio-update.json"
NETWORK = (urllib.error.URLError, ConnectionError, TimeoutError, http.client.HTTPException, ssl.SSLError, socket.gaierror)


def describe(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return f"GitHub HTTP {exc.code}"
    if isinstance(exc, urllib.error.URLError):
        return describe(exc.reason)
    if isinstance(exc, ssl.SSLError):
        return "ошибка TLS. Проверьте дату компьютера и сертификаты"
    if isinstance(exc, TimeoutError):
        return "истекло время ожидания ответа"
    if isinstance(exc, socket.gaierror):
        return "не удалось определить адрес сервера (DNS)"
    if isinstance(exc, PermissionError):
        return "нет прав на запись или файл занят"
    if getattr(exc,"errno",None) == errno.ENOSPC or getattr(exc,"winerror",None) == 112:
        return "недостаточно места на диске"
    if isinstance(exc, (ConnectionError, http.client.HTTPException)):
        return "соединение прервано"
    if isinstance(exc, json.JSONDecodeError):
        return "сервер не вернул сведения о версии"
    if isinstance(exc,ValueError):
        return str(exc)[:155]
    return type(exc).__name__ + " " + str(getattr(exc,"winerror",None) or getattr(exc,"errno",""))


def latest(portable):
    failures=[]
    for url, timeout in [(API,15),(MANIFEST,20),(API,25)]:
        try:
            with fetch(url,timeout) as r:
                release=json.loads(r.read(1024**2))
            if not isinstance(release,dict):
                raise ValueError("Неверный ответ сервера")
            break
        except NETWORK + (ValueError,) as exc:
            failures.append(describe(exc))
    else:
        raise ValueError("GitHub API — "+failures[-1]+". Резервный канал — "+failures[1])

    if release.get("draft") is not False or release.get("prerelease") is not False:
        raise ValueError("Нет стабильного релиза")
    tag = release.get("tag_name", "")
    if not tag.startswith("studio-v"):
        raise ValueError("Последний релиз не относится к Studio")
    v = tag[8:]
    if version(v) <= version(CURRENT):
        return dict(version=v, state="current")
    name = f"Bridge-Studio-{v}" + ("-Portable.zip" if portable else "-Setup.exe")
    asset = next(
        (
            x
            for x in release["assets"]
            if x.get("name") == name and x.get("state") == "uploaded"
        ),
        None,
    )
    if (
        not asset
        or not re.fullmatch(r"sha256:[a-f0-9]{64}", asset.get("digest") or "")
        or not 0 < asset["size"] <= CAP
    ):
        raise ValueError("Для этой сборки ещё нет файла с контрольной суммой")
    return dict(
        state="available",
        version=v,
        size=asset["size"],
        digest=asset["digest"],
        name=name,
        notes=str(release.get("body") or "")[:480],
    )


def check_package(path, info):
    with path.open("rb") as f:
        if (
            path.stat().st_size != info["size"]
            or "sha256:" + hashlib.file_digest(f, "sha256").hexdigest()
            != info["digest"]
        ):
            raise ValueError("Файл обновления не прошёл проверку SHA-256")


def download(info, folder, progress):
    url = f"https://github.com/{REPO}/releases/download/studio-v{info['version']}/{info['name']}"
    target = folder / info["name"]
    with fetch(url, 50) as r, target.open("xb") as f:
        while block := r.read(256 * 1024):
            if f.tell() + len(block) > info["size"]:
                raise ValueError("Превышен размер файла обновления")
            f.write(block)
            progress(f.tell())
    if target.stat().st_size < info["size"]:
        raise ConnectionError("Incomplete download")
    check_package(target, info)
    return target


def prepare(pkg, info, home, root, *, portable=None):
    check_package(pkg, info)
    if portable is None:
        portable = (home / "portable.flag").is_file()
    target = pkg
    out = pkg.parent
    needed = 0 if portable else info["size"] * 5
    if portable:
        with zipfile.ZipFile(pkg) as archive:
            needed += sum(x.file_size for x in archive.infolist())
    if shutil.disk_usage(out).free < needed + 16 * 1024**2:
        raise ValueError(f"Недостаточно места для установки. Нужно около {needed//1048576+17} МиБ в {out}")
    if portable:
        with zipfile.ZipFile(pkg) as z:
            if sum(f.file_size for f in z.infolist()) > 1024**3 or any(
                not p.startswith("Bridge Studio/")
                or ".." in p
                or ":" in p
                or "\\" in p
                or p.lower().startswith("bridge studio/workspace")
                for p in z.namelist()
            ):
                raise ValueError("Неверный архив Studio")
            z.extractall(out)
        target = out / "Bridge Studio" / "Bridge Studio.exe"
        if not target.is_file() or not (target.parent / "portable.flag").is_file():
            raise ValueError("В архиве отсутствует переносная версия")
        # The updater swaps application files only. Workspace and workspace.path stay in place.
        if len(str(home / "binaries/engine/_internal/python313.dll"))>=245:
            raise ValueError("Перенесите Portable в папку с коротким путём")
    # Both modes use the engine’s SQLite snapshot. Never clone user projects into the installer cache.
    return target


class Updates:
    def __init__(self, home, root, executable=""):
        self.home = home
        self.root = root
        self.portable = (home / "portable.flag").is_file() and not (
            executable.lower()=="bridge-studio.exe" and (home/"uninstall.exe").is_file())
        self.state = {"state": "idle"}
        self.package = None
        self.lock = threading.Lock()

    def status(self):
        with self.lock:
            return dict(self.state, portable=self.portable, current=CURRENT, home=str(self.home), workspace=str(self.root))

    def set(self, **kwargs):
        with self.lock:
            self.state = kwargs

    def begin(self, action):
        with self.lock:
            if self.state["state"] in ("checking", "downloading", "ready"):
                return
            old = self.state.copy()
            if action == "download":
                if old["state"] != "available":
                    raise ValueError("Сначала проверьте наличие обновлений")
                self.state = dict(old, state="downloading", received=0)
            else:
                self.state = dict(state="checking")
        threading.Thread(target=self.worker, args=(action, old), daemon=True).start()

    def worker(self, action, old):
        folder = None
        try:
            if action == "check":
                self.set(**latest(self.portable), checked=int(time.time()))
                return
            parent = self.home / "StudioCache"
            cache = parent / ("portable-update.zip" if self.portable else "setup-update.exe")
            if cache.resolve() != cache.absolute() or cache.is_symlink() or parent.is_symlink():
                raise ValueError("Папка обновлений содержит ссылку")
            parent.mkdir(exist_ok=True)
            if cache.is_file():
                try:
                    check_package(cache, old)
                except ValueError:
                    pass
                else:
                    self.package = cache
                    self.set(**dict(old, state="ready"))
                    return
            if shutil.disk_usage(parent).free < old["size"] * 2:
                raise ValueError("Недостаточно места для обновления")
            folder = Path(tempfile.mkdtemp(prefix=".studio-update-",dir=parent))
            for attempt in range(1,4):
                try:
                    self.set(**dict(old,state="downloading",received=0,attempt=attempt))
                    self.package = download(old,folder,lambda n: self.set(**dict(old,state="downloading",received=n,attempt=attempt)))
                    break
                except NETWORK as exc:
                    if attempt==3 or isinstance(exc,ssl.SSLError) or (isinstance(exc,urllib.error.HTTPError) and exc.code not in (408,429,500,502,503,504)):
                        raise
                    (folder/old["name"]).unlink(missing_ok=True)
                    time.sleep(attempt)
            self.package.replace(cache)
            self.package = cache
            folder.rmdir()
            self.set(**dict(old, state="ready"))
            return
        except Exception as exc:
            error = ("Проверка версии" if action=="check" else "Загрузка обновления")+" — "+describe(exc)
            if action=="download" and isinstance(exc, OSError) and not isinstance(exc, NETWORK):
                error+=". Папка "+str(parent)
        if folder:
            # Remove only the new, incomplete package.
            try:
                (folder / old["name"]).unlink(missing_ok=True)
                folder.rmdir()
            except OSError:
                pass
        self.set(state="error", error=error)

    def install(self):
        info = self.status()
        if info["state"] != "ready" or not self.package:
            raise ValueError("Сначала скачайте обновление")
        try:
            if not self.portable:
                return prepare(self.package, info, self.home, self.root, portable=False)
            if not (self.home / "portable.flag").is_file():
                raise ValueError("Не найден маркер Portable. Перезапустите Studio.")
            # Only stage executable files when installation is actually requested.
            # Python 3.13 on Windows makes mkdtemp private (0700). Same-volume
            # moves can carry that ACL into the live EXE after an elevated update.
            # Inherit the installation directory ACL for the payload only.
            stage = self.home / (".studio-update-" + secrets.token_hex(16))
            stage.mkdir(mode=0o777 if os.name == "nt" else 0o700)
            try:
                pkg = self.package.replace(stage / info["name"])
                return prepare(pkg, info, self.home, self.root)
            except Exception:
                # This new directory has never held a running app or user data.
                shutil.rmtree(stage, ignore_errors=True)
                raise
        except Exception as exc:
            message="Подготовка — "+describe(exc)+". Исходная папка осталась на месте."
            self.set(state="error",error=message)
            raise ValueError(message) from exc

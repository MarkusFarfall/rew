"""Public Studio releases. No gh, tokens or remote commands."""

from pathlib import Path
import hashlib
import json
import re
import shutil
import tempfile
import threading
import time
import urllib.request
import urllib.error
import zipfile

CURRENT = "4.2.0"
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


def latest(portable):
    with fetch(API, 10) as r:
        release = json.loads(r.read(1024**2))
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
    check_package(target, info)
    return target


def prepare(pkg, info, home, root):
    check_package(pkg, info)
    portable = (home / "portable.flag").is_file()
    target = pkg
    out = pkg.parent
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
        if (home / "workspace.path").exists():
            (target.parent / "workspace.path").write_text(str(root), encoding="utf-8")
            shutil.copytree(root, out / "Workspace-backup", symlinks=True)
        else:
            shutil.copytree(root, target.parent / "Workspace", symlinks=True)
    else:
        shutil.copytree(root, out / "Workspace-backup", symlinks=True)
    return target


class Updates:
    def __init__(self, home, root):
        self.home = home
        self.root = root
        self.portable = (home / "portable.flag").exists()
        self.state = {"state": "idle"}
        self.package = None
        self.lock = threading.Lock()

    def status(self):
        with self.lock:
            return dict(self.state, portable=self.portable, current=CURRENT)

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
            parent = self.home.parent if self.portable else self.root.parent
            if shutil.disk_usage(parent).free < old["size"] * 2:
                raise ValueError("Недостаточно места для обновления")
            folder = Path(
                tempfile.mkdtemp(prefix="Studio-" + old["version"] + "-", dir=parent)
            )
            self.package = download(
                old,
                folder,
                lambda n: self.set(**dict(old, state="downloading", received=n)),
            )
            self.set(**dict(old, state="ready"))
            return
        except urllib.error.HTTPError as e:
            error = f"GitHub вернул HTTP {e.code}. Попробуйте позже."
        except (ValueError, KeyError, TypeError) as e:
            error = (
                str(e)[:140] if isinstance(e, ValueError) else "Неполный ответ GitHub"
            )
        except Exception:
            error = "Не удалось проверить или скачать обновление. Проверьте сеть и свободное место."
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
            return prepare(self.package, info, self.home, self.root)
        except Exception:
            self.set(
                state="error",
                error="Подготовка не удалась. Исходная папка осталась на месте.",
            )
            raise

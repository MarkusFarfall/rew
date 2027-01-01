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
import ctypes as ct
import urllib.parse

CURRENT = "7.3.2"
REPO = "MarkusFarfall/rew"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
CAP = 300 * 1024**2


def version(v):
    if not isinstance(v, str) or not re.fullmatch(r"\d{1,5}\.\d{1,5}\.\d{1,5}", v):
        raise ValueError("Неизвестный формат версии Studio")
    return tuple(map(int, v.split(".")))


def fetch(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": "BridgeStudio/" + CURRENT})
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError:
        raise
    except NETWORK as exc:
        if os.name != "nt":
            raise
        try:
            return WindowsDownload(url, timeout)
        except urllib.error.HTTPError:
            raise
        except OSError as fallback:
            raise TransportFailure(describe(exc),fallback) from None


class TransportFailure(ConnectionError):
    def __init__(self, primary, fallback):
        code=getattr(fallback,"winerror",None)
        detail={12002:"таймаут",12007:"DNS",12029:"нет соединения",12030:"разрыв соединения",
                12175:"не удалось проверить защищённое соединение",12037:"срок сертификата",
                12038:"имя в сертификате",12045:"недоверенный сертификат"}.get(code,"сбой подключения")
        self.detail=f"{primary}. WinHTTP {code or ''} — {detail}"
        super().__init__(self.detail)


class WindowsDownload:
    """Read-only public release downloads via Schannel and Windows proxy settings."""
    def __init__(self,url,timeout):
        self.api=ct.WinDLL("winhttp",use_last_error=True)
        self.handles=[]
        try:
            self.open(url,timeout)
        except BaseException:
            self.close()
            raise

    def invoke(self,name,types,*args,handle=False):
        fn=getattr(self.api,"WinHttp"+name)
        fn.argtypes=types
        fn.restype=ct.c_void_p if handle else ct.c_int
        result=fn(*args)
        if not result:
            raise ct.WinError(ct.get_last_error())
        if handle:
            self.handles.append(result)
        return result

    def open(self,url,timeout):
        ptr,num,text=ct.c_void_p,ct.c_uint32,ct.c_wchar_p
        call=self.invoke
        session=call("Open",[text,num,text,text,num],"BridgeStudio/"+CURRENT,4,None,None,0,handle=True)
        call("SetTimeouts",[ptr,num,num,num,num],session,4000,5000,10000,int(timeout*1000))
        for _ in range(6):
            parsed=urllib.parse.urlsplit(url)
            if parsed.scheme!="https" or parsed.netloc not in (
                "api.github.com","github.com","release-assets.githubusercontent.com",
                "objects.githubusercontent.com","github-releases.githubusercontent.com"):
                raise ValueError("Неожиданный адрес загрузки GitHub")
            conn=call("Connect",[ptr,text,ct.c_ushort,num],session,parsed.hostname,443,0,handle=True)
            path=parsed.path+("?" + parsed.query if parsed.query else "")
            h=call("OpenRequest",[ptr,text,text,text,text,ptr,num],conn,"GET",path,
                   None,None,None,0x00800000,handle=True)
            # No cookies, automatic redirects or implicit authentication.
            flags=num(1|2|4)
            call("SetOption",[ptr,num,ptr,num],h,63,ct.byref(flags),4)
            call("SendRequest",[ptr,text,num,ptr,num,num,ptr],h,None,0,None,0,0,None)
            call("ReceiveResponse",[ptr,ptr],h,None)
            query=[ptr,num,text,ptr,ptr,ptr]
            code,size=num(),num(4)
            call("QueryHeaders",query,h,19|0x20000000,None,ct.byref(code),ct.byref(size),None)
            if code.value==200:
                self.h=h
                return
            if code.value not in (301,302,303,307,308):
                raise urllib.error.HTTPError(API,code.value,"GitHub",{},None)
            location=ct.create_unicode_buffer(16384)
            size=num(ct.sizeof(location))
            call("QueryHeaders",query,h,33,None,location,ct.byref(size),None)
            url=urllib.parse.urljoin(url,location.value)
        raise ValueError("Слишком много перенаправлений GitHub")

    def read(self,size):
        ptr,num=ct.c_void_p,ct.c_uint32
        buf=ct.create_string_buffer(size)
        total=0
        while total<size:
            n=num()
            try:
                self.invoke("ReadData",[ptr,ptr,num,ptr],self.h,ct.byref(buf,total),size-total,ct.byref(n))
            except OSError as exc:
                raise TransportFailure("Загрузка прервана",exc) from None
            if not n.value:
                break
            total+=n.value
        return buf.raw[:total]

    def close(self):
        while self.handles:
            self.api.WinHttpCloseHandle(ct.c_void_p(self.handles.pop()))

    def __enter__(self):return self
    def __exit__(self,*args):self.close()


MANIFEST = f"https://github.com/{REPO}/releases/latest/download/studio-update.json"
NETWORK = (urllib.error.URLError, ConnectionError, TimeoutError, http.client.HTTPException, ssl.SSLError, socket.gaierror)


def describe(exc):
    if isinstance(exc,TransportFailure):
        return exc.detail
    if isinstance(exc,ssl.SSLCertVerificationError):
        code=getattr(exc,"verify_code",None)
        problem={9:"сертификат ещё не действует",10:"срок сертификата истёк",
                 18:"самоподписанный сертификат",19:"недоверенная цепочка",20:"не найден издатель",
                 62:"имя сервера не совпало"}.get(code,"проверка сертификата не пройдена")
        return f"TLS {code or 0} — {problem}"
    if isinstance(exc, urllib.error.HTTPError):
        return f"GitHub HTTP {exc.code}"
    if isinstance(exc, urllib.error.URLError):
        return describe(exc.reason)
    if isinstance(exc, ssl.SSLError):
        return "ошибка TLS" + (" ("+exc.reason+")" if getattr(exc,"reason",None) else "")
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


def download(info, folder, progress, *, native=False):
    url = f"https://github.com/{REPO}/releases/download/studio-v{info['version']}/{info['name']}"
    target = folder / info["name"]
    if native:
        try:
            source=WindowsDownload(url,50)
        except urllib.error.HTTPError:
            raise
        except OSError as exc:
            raise TransportFailure("TLS при загрузке",exc) from None
    else:
        source=fetch(url,50)
    with source as r, target.open("xb") as f:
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
            native=False
            for attempt in range(1,4):
                try:
                    self.set(**dict(old,state="downloading",received=0,attempt=attempt))
                    self.package = download(old,folder,lambda n: self.set(**dict(old,state="downloading",received=n,attempt=attempt)),native=native)
                    break
                except NETWORK as exc:
                    if os.name=="nt" and isinstance(exc,ssl.SSLError):
                        native=True
                    if attempt==3 or (isinstance(exc,urllib.error.HTTPError) and exc.code not in (408,429,500,502,503,504)):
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

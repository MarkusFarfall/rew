"""Offline recovery to one tested release. Never run the system uninstaller."""
from pathlib import Path
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import zipfile

VERSION = "6.9.2"
ARCHIVE = "68321b7fcb5a2439a75f46971ee9592a8ef0f06e4f31a692a3596c0ea19c838d"
SETUP = "83ed14cdfdefc46359702b8f2ddb6a56fbe160bbfe1d0668f0e81cf1b748c4c5"
INSTALLED_EXE = "4f8885bf62889e260d6da3e57d3e5de88c3aaa177b014a0be3445558b7949280"
PORTABLE = "Bridge Studio.exe"
INSTALLED = "bridge-studio.exe"


def verified(path, digest):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError("Повреждён пакет восстановления. Повторно скачайте Studio с GitHub.")


def bundle(base):
    """Verify both GitHub assets at build time. Ship shared binaries only once."""
    cache = base / "binaries" / "recovery"
    cache.mkdir(parents=True, exist_ok=True)
    portable = base / "release" / f"Bridge-Studio-{VERSION}-Portable.zip"
    setup = portable.with_name(f"Bridge-Studio-{VERSION}-Setup.exe")
    verified(portable, ARCHIVE)
    verified(setup, SETUP)
    with tempfile.TemporaryDirectory(dir=base / "release") as tmp, zipfile.ZipFile(portable) as z:
        tool = shutil.which("7z") or str(Path(os.environ["ProgramFiles"]) / "7-Zip/7z.exe")
        subprocess.run([tool, "x", "-y", "-o"+tmp, str(setup)], check=True, stdout=subprocess.DEVNULL)
        exe = Path(tmp) / INSTALLED
        verified(exe, INSTALLED_EXE)
        files = {p.relative_to(exe.parent).as_posix():p for p in (exe.parent/"binaries").rglob("*") if p.is_file()}
        if set(files) != {n.removeprefix("Bridge Studio/") for n in z.namelist() if n.startswith("Bridge Studio/binaries/")}:
            raise ValueError("Recovery packages differ")
        for name,p in files.items():
            if p.read_bytes()!=z.read("Bridge Studio/"+name):
                raise ValueError("Recovery payload mismatch "+name)
        shutil.copyfile(exe, cache/"installed.bin")
        shutil.copyfile(portable, cache/"portable.bin")


def prepare(home, root, portable, executable, history):
    """Keep the originals in StudioCache. Stage only authenticated application files."""
    name = PORTABLE if portable else INSTALLED
    if executable.lower()!=name.lower() or not (home/name).is_file() or (home/"portable.flag").exists()!=portable:
        raise ValueError("Тип установки не совпадает с запущенной Studio. Проверьте папку программы.")
    for path in (home,home/name,home/"binaries",home/"StudioCache",root):
        if not path.is_absolute() or path.resolve()!=path or path.is_symlink() or path.is_junction():
            raise ValueError("Откат недоступен для папки со ссылкой. Проверьте пути программы и данных.")
    if root.is_relative_to(home/"binaries") or root.is_relative_to(home/"StudioCache"):
        raise ValueError("Перенесите рабочую папку за пределы служебных файлов Studio.")
    if not root.is_dir():
        raise ValueError("Диск с рабочими данными недоступен.")
    recovery=home/"binaries/recovery"
    archive=recovery/"portable.bin"
    verified(archive,ARCHIVE)
    if not portable:
        verified(recovery/"installed.bin",INSTALLED_EXE)
    cache=home/"StudioCache"
    cache.mkdir(exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        space=sum(f.file_size for f in z.infolist())+32*1024**2
        if shutil.disk_usage(home).free<space:
            raise ValueError(f"Для отката нужно {space//1048576+1} МиБ в папке программы.")
        stage=cache/("rollback-"+secrets.token_hex(6))
        stage.mkdir(mode=0o777)
        try:
            new=stage/"next"
            new.mkdir()
            for member in z.namelist():
                if not member.startswith("Bridge Studio/binaries/"):
                    continue
                path=new/member.removeprefix("Bridge Studio/")
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(z.read(member))
            if portable:
                (new/name).write_bytes(z.read("Bridge Studio/"+PORTABLE))
            else:
                shutil.copyfile(recovery/"installed.bin",new/name)
                verified(new/name,INSTALLED_EXE)
            if not (new/"binaries/agent/mcp-agent-v12.20.zip").is_file():
                raise ValueError("Нет агента для восстановления")
            # Ensure the previous engine really starts, without accessing the user's settings.
            with tempfile.TemporaryDirectory(dir=stage) as tmp:
                data=Path(tmp)/"Workspace"
                env=dict(os.environ,STUDIO_DATA=str(data),STUDIO_CONFIG=str(Path(tmp)/"Config"),
                         STUDIO_AGENT=str(new/"binaries/agent/mcp-agent-v12.20.zip"),STUDIO_ISOLATED="1",
                         STUDIO_APP_EXE=name,PYINSTALLER_RESET_ENVIRONMENT="1")
                result=subprocess.run([new/"binaries/engine/engine.exe"],env=env,cwd=new,
                    input=b'{"action":"storage"}\n',capture_output=True,timeout=25,
                    creationflags=subprocess.CREATE_NO_WINDOW,check=True)
                if Path(json.loads(result.stdout)["value"]["path"])!=data:
                    raise ValueError("Проверка запуска предыдущей Studio не прошла")
            manifest={}
            for p in new.rglob("*"):
                if p.is_file():
                    with p.open("rb") as f:
                        manifest[p.relative_to(new).as_posix()]=hashlib.file_digest(f,"sha256").hexdigest()
            index=stage/"files.txt"
            index.write_text("".join(digest+" "+name+"\n" for name,digest in manifest.items()),encoding="utf8")
            if (root/"projects.sqlite3").exists():
                history.clone_history(root,stage/"history")
            return stage,hashlib.sha256(index.read_bytes()).hexdigest()
        except Exception:
            # Never remove a completed history backup, or any original installation files.
            if not (stage/"history").exists():
                shutil.rmtree(stage,ignore_errors=True)
            raise


# Wait for Tauri and its engine to exit. Preserve the entire outgoing program.
# Move() fails if a destination already exists, including on an interrupted retry.
SWITCH = r"""$ErrorActionPreference='Stop'
$root=$env:STUDIO_ROOT
$stage=$env:STUDIO_STAGE
$name=$env:STUDIO_EXE
if(($name -notin @('Bridge Studio.exe','bridge-studio.exe')) -or
   ([IO.Path]::GetDirectoryName($stage) -ne (Join-Path $root 'StudioCache')) -or
   ([IO.Path]::GetFileName($stage) -notmatch '^rollback-[a-f0-9]{12}$')){exit 2}
$exe=Join-Path $root $name
$bin=Join-Path $root 'binaries'
$old=Join-Path $stage 'previous'
$new=Join-Path $stage 'next'
$priorExe=Join-Path $old $name
$priorBin=Join-Path $old 'binaries'
$newExe=Join-Path $new $name
$newBin=Join-Path $new 'binaries'
$test=$env:STUDIO_SWAP_TEST -eq '1'
foreach($p in @($env:STUDIO_PARENT,$env:STUDIO_ENGINE)){
  $process=Get-Process -Id ([int]$p) -ErrorAction SilentlyContinue
  if($process -and !$process.WaitForExit(30000)){exit 3}
}
$savedApp=$false
$savedBin=$false
$putApp=$false
$putBin=$false
try {
  function Read-StudioDigest([string]$path){
    $sha=[Security.Cryptography.SHA256]::Create()
    $stream=[IO.File]::OpenRead($path)
    try { return [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-','') }
    finally { $stream.Dispose(); $sha.Dispose() }
  }
  $index=Join-Path $stage 'files.txt'
  if((Read-StudioDigest $index) -ne $env:STUDIO_INDEX){throw 'Recovery list changed'}
  $items=[IO.File]::ReadAllLines($index)
  $files=[IO.Directory]::GetFiles($new,'*',[IO.SearchOption]::AllDirectories)
  if($files.Length -ne $items.Length){throw 'Recovery contents changed'}
  foreach($entry in $items){
    $file=Join-Path $new $entry.Substring(65)
    if((Read-StudioDigest $file) -ne $entry.Substring(0,64)){throw 'Recovery checksum failed'}
  }
  if(!(Test-Path -LiteralPath $env:STUDIO_WORKSPACE -PathType Container)){throw 'Workspace unavailable'}
  if(Test-Path -LiteralPath $old){throw 'Already started'}
  [IO.Directory]::CreateDirectory($old) | Out-Null
  [IO.File]::Move($exe,$priorExe)
  $savedApp=$true
  [IO.Directory]::Move($bin,$priorBin)
  $savedBin=$true
  [IO.Directory]::Move($newBin,$bin)
  $putBin=$true
  [IO.File]::Move($newExe,$exe)
  $putApp=$true
  if(!$test){
    $app=Start-Process -FilePath $exe -WorkingDirectory $root -PassThru
    if($app.WaitForExit(4000)){throw 'Previous Studio did not start'}
  }
} catch {
  $failure=$_.Exception.Message
  if($putApp){[IO.File]::Move($exe,$newExe)}
  if($putBin){[IO.Directory]::Move($bin,$newBin)}
  if($savedBin){[IO.Directory]::Move($priorBin,$bin)}
  if($savedApp){[IO.File]::Move($priorExe,$exe)}
  [IO.File]::WriteAllText((Join-Path $stage "error.txt"),$failure)
  if(!$test){Start-Process -FilePath $exe -WorkingDirectory $root}
  exit 1
}
exit 0
"""


def launch(home,root,portable,executable,history,services):
    try:
        stage,index=prepare(home,root,portable,executable,history)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Откат остановлен до замены. Проверьте пакет, базу и место в папке Studio. "+type(exc).__name__) from exc
    services.powershell(SWITCH,STUDIO_ROOT=str(home),STUDIO_STAGE=str(stage),STUDIO_INDEX=index,
        STUDIO_EXE=PORTABLE if portable else INSTALLED,STUDIO_WORKSPACE=str(root),
        STUDIO_PARENT=str(os.getppid()),STUDIO_ENGINE=str(os.getpid()),STUDIO_SWAP_TEST="")
    return str(stage)


if __name__=="__main__":
    bundle(Path(__file__).resolve().parent)

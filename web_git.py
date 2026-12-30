"""Desktop-only delivery. Only Studio-owned clones, no remote shell commands."""
from pathlib import Path
import os
import hashlib
import re
import subprocess

from web_project import require, plain


def invoke(root,*args,timeout=40):
    env={k:v for k,v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0",GCM_INTERACTIVE="never")
    p=subprocess.run(["git","-c","core.hooksPath=NUL" if os.name=="nt" else "core.hooksPath=/dev/null",
                      "-c","protocol.ext.allow=never",*args],cwd=root,env=env,capture_output=True,
                     timeout=timeout,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    require(not p.returncode,"Git "+args[0]+" failed. Check access, branch and local changes.")
    return p.stdout.decode("utf8","replace").strip()


def clone(parent,url,root,branch=""):
    require(re.fullmatch(r"https://github\.com/[a-zA-Z0-9_-]+/[a-zA-Z0-9_.-]+",url) and url.split("/")[-1] not in (".",".."),"Нужна ссылка https://github.com/owner/repo без ключей")
    require(root.parent==parent and plain(parent) and not root.exists(),"Invalid target")
    args=[]
    if branch:
        require(re.fullmatch(r"[\w][\w./-]{0,150}",branch),"Проверьте имя ветки")
        invoke(parent,"check-ref-format","--branch",branch)
        invoke(parent,"ls-remote","--exit-code","--heads",url,"refs/heads/"+branch)
        args=["--branch",branch,"--single-branch"]
    invoke(parent,"clone","--no-recurse-submodules",*args,"--",url,root.name,timeout=160)
    return inspect(root)


def inspect(root):
    require((root/".git").is_dir() and plain(root/".git"),"Choose a Git repository root")
    branch=invoke(root,"symbolic-ref","--short","HEAD")
    require(re.fullmatch(r"[\w][\w./-]*",branch),"Unsupported branch")
    changes=invoke(root,"status","--porcelain=v1","--untracked-files=all")
    return dict(branch=branch,head=invoke(root,"rev-parse","HEAD"),changes=changes.splitlines()[:80],clean=not changes,files=index_files(root) if changes else [],tree=hashlib.sha256(invoke(root,"diff","--cached","--raw","--no-abbrev","-z").encode()).hexdigest())


def remote(root,url,branch):
    require(invoke(root,"remote","get-url","--push","--all","origin")==url and invoke(root,"remote","get-url","origin")==url,"Origin changed")
    ref="refs/heads/"+branch
    line=invoke(root,"ls-remote","--exit-code",url,ref)
    return line.split()[0]


def publish(root,url,branch,head):
    info=inspect(root)
    require(info["clean"] and info["branch"]==branch and info["head"]==head,"Review the current clean commit first")
    before=remote(root,url,branch)
    if before==head:
        return dict(confirmed=True,head=head)
    invoke(root,"merge-base","--is-ancestor",before,head)
    if preflight(root,head):invoke(root,"lfs","push","origin",head,timeout=180)
    try:
        invoke(root,"push","--no-follow-tags",url,head+":refs/heads/"+branch,timeout=100)
    except (ValueError,subprocess.TimeoutExpired):
        pass
    try:
        after=remote(root,url,branch)
    except (ValueError,subprocess.TimeoutExpired):
        return dict(confirmed=False,unknown=True,head=head)
    return dict(confirmed=after==head,remote=after,head=head,unchanged=after==before)


def commit(root,branch,head,message,tree=None):
    # Only the index explicitly prepared and reviewed by the local user.
    from web_project import resolve
    info=inspect(root)
    require(info["branch"]==branch and info["head"]==head,"Changed branch or commit")
    paths=invoke(root,"diff","--cached","--name-only","-z").strip("\0").split("\0")
    require(paths and paths[0] and message.strip() and len(message)<=180,"Выберите файлы в Git и введите название коммита")
    for name in paths:
        resolve(root,name)
    if tree:require(tree==info["tree"],"Состав коммита изменился")
    invoke(root,"commit","-m",message)
    return inspect(root)

def index_files(root):
    from web_project import resolve,sha
    result=[]
    for rel in invoke(root,"ls-files","-z","--modified","--others","--exclude-standard").split("\0"):
        if not rel or len(result)>=80:continue
        try:
            p=resolve(root,rel)
            if p.is_file():result.append(dict(path=rel,sha=sha(p)))
        except (ValueError,OSError):continue
    return result

def stage(root,branch,head,items):
    from web_project import resolve,sha
    require(isinstance(items,list) and 0<len(items)<=80,"Выберите файлы")
    now=inspect(root)
    require(now["branch"]==branch and now["head"]==head,"Изменилась ветка")
    names=[]
    for item in items:
        p=resolve(root,item["path"])
        require(p.is_file() and sha(p)==item["sha"],"Файл изменился, обновите статус")
        names.append(":(literal)"+item["path"])
    invoke(root,"add","--",*names)
    return inspect(root)

def preflight(root,head):
    import json
    from web_project import resolve,glb
    tracked=set(invoke(root,"ls-tree","-rz","--name-only",head).split("\0"))
    for name in tracked:
        if name.endswith(".glb"):
            p=resolve(root,name)
            require(p.is_file(),"Нет GLB из текущего коммита")
            with p.open("rb") as stream:
                require(stream.read(4)==b"glTF","Вместо модели найден указатель Git LFS")
            require(not glb(p)["validator"]["numErrors"],"Повреждён GLB")
        if name=="model.json":
            asset=json.loads(resolve(root,name).read_text("utf-8-sig")).get("asset")
            if asset:
                require(asset.removeprefix("./") in tracked,"Модель отсутствует в коммите")
    if any(name.endswith(".gitattributes") for name in tracked):
        require(not (root/".lfsconfig").exists(),"Проверьте нестандартный сервер LFS вручную")
        items=invoke(root,"lfs","ls-files","--name-only")
        if items:
            invoke(root,"lfs","fsck","--objects",head)
            return True
    return False

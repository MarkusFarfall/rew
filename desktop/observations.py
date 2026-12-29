"""Local metadata only. No arbitrary editor paths, no changes to checkpoint revisions."""
from contextlib import closing
import os
from pathlib import Path
import re
import sqlite3
import time

import output_policy

EXT = set(".blend .fbx .glb .gltf .obj .usd .usdz .stl .unity .prefab .cs .py .shader .mat .anim .controller .png .jpg .jpeg .webp .exr .mp4 .mov .webm .wav .ogg .zip .pdf .md".split())
SKIP = {"library","logs","obj","temp","node_modules","__pycache__","packages","cache"}


def inspect(root, task, base, jobs):
    # Scan only the dedicated directory. Never walk a common project parent or all of exchange.
    if not re.fullmatch(r"[\w-]{1,80}", task):
        return
    paths = []
    for (label,) in jobs:
        if re.fullmatch("job-[a-f0-9]{16}", label):
            paths.append(root/"exchange"/"exports"/(label+".blend"))
    import render_jobs
    for rel in render_jobs.recent(root/"exchange",[label for label, in jobs],previews=True):
        paths.append(root/"exchange"/rel)
    stack = [(base/task,0)] if base else []
    stack.extend((root/"exchange"/group/task,0) for group in ("renders","exports"))
    remaining = 2500
    while stack and remaining > 0:
        folder, depth = stack.pop()
        try:
            if folder.resolve()!=folder.absolute() or not folder.is_dir():
                continue
            with os.scandir(folder) as entries:
                for e in entries:
                    remaining -= 1
                    if remaining < 0:
                        break
                    if e.name.startswith((".", "~")) or e.is_symlink():
                        continue
                    if e.is_dir(follow_symlinks=False):
                        if depth < 5 and e.name.casefold() not in SKIP:
                            stack.append((Path(e.path), depth+1))
                    elif Path(e.name).suffix.lower() in EXT:
                        paths.append(Path(e.path))
        except (OSError, RuntimeError):
            continue
    for path in paths:
        try:
            if len(str(path))>1024 or path.resolve()!=path.absolute() or not path.is_file():
                continue
            stat=path.stat()
            if stat.st_nlink==1 and stat.st_size:
                yield str(path),stat.st_size,stat.st_mtime_ns
        except (OSError,RuntimeError):
            continue


def similar_views(db, root, task, started, changed):
    """Local advisory only. Compare three versions of one named view in the current run."""
    import json
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='critic_settings'").fetchone():
        return
    row=db.execute("SELECT prefs FROM critic_settings WHERE task=?",(task,)).fetchone()
    if not row:
        return
    prefs=json.loads(row[0])
    if not isinstance(prefs,dict) or not prefs.get("discover") or prefs.get("mode")!="auto":
        return
    import critic
    import critic_frames
    from PIL import Image,ImageChops,ImageStat
    exch=root/"exchange"
    folder=exch/"renders"/task
    newest=sorted((f for f in changed if Path(f[0]).parent==folder),key=lambda f:-f[2])
    labels={}
    for raw,_,stamp in newest:
        if stamp>=started:
            key=critic.version_key(Path(raw).name)
            if key and re.search(r"\.(?:jpg|jpeg|png|webp)$",key[1],re.I):
                labels.setdefault(key[:2],key[2])
    if not labels:
        return
    rows=db.execute("SELECT name,sha FROM critic_frames WHERE task=? AND role='result' AND excluded=0 AND added>=? ORDER BY added DESC LIMIT 80",(task,started/1e9)).fetchall()
    db.execute("""CREATE TABLE IF NOT EXISTS review_signals(
        task TEXT PRIMARY KEY, started INTEGER, sample TEXT, similar INTEGER, told INTEGER)""")
    for (prefix,suffix),version in list(labels.items())[:3]:
        found=[]
        for name,digest in rows:
            if (exch/name).parent!=folder:
                continue
            key=critic.version_key(Path(name).name)
            if key and key[:2]==(prefix,suffix) and key[2]<=version:
                found.append((key[2],name,digest))
        group=sorted(found,reverse=True)[:3]
        if len(group)<3 or group[0][0]!=version or len({f[0] for f in group})<3:
            continue
        # Never send paths, local pixels or inferred defects to an external model.
        images=[]
        for _,name,digest in group:
            if not critic_frames.valid(exch,name):
                break
            try:
                im,actual=critic_frames._load(exch/name,(128,128))
                if actual!=digest or (images and im.size!=images[0].size):
                    break
                images.append(im)
            except (OSError,ValueError,Image.DecompressionBombError):
                break
        if len(images)!=3:
            continue
        delta=max(sum(ImageStat.Stat(ImageChops.difference(a,b)).mean)/3 for a,b in zip(images,images[1:]))
        sample=" → ".join("v"+str(v) for v,_,_ in group[::-1])
        with db:
            db.execute("""INSERT INTO review_signals VALUES(?,?,?,?,0)
                ON CONFLICT(task) DO UPDATE SET started=excluded.started, sample=excluded.sample,
                similar=excluded.similar, told=CASE WHEN started=excluded.started THEN told ELSE 0 END""",
                (task,started,sample,int(delta<4)))
        if delta<4:
            break


def scan(path, root, previous):
    settings=output_policy.status(root)
    base=None if settings.get("error") else Path(settings["base"])
    current={}
    with closing(sqlite3.connect(path,timeout=2)) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS file_observations (
            task TEXT, path TEXT, bytes INTEGER, modified INTEGER, PRIMARY KEY(task,path))""")
        tasks=db.execute("""SELECT r.task, max(r.started) FROM runs r
            WHERE (SELECT state FROM revisions WHERE project=r.task ORDER BY rev DESC LIMIT 1)='active'
            GROUP BY r.task ORDER BY max(r.started) DESC LIMIT 12""").fetchall()
        for task,started in tasks:
            jobs=db.execute("SELECT label FROM task_renders WHERE task=? ORDER BY created DESC LIMIT 12",(task,)).fetchall()
            files=set(sorted(inspect(root,task,base,jobs),key=lambda f:-f[2])[:64])
            current[task]=files
            stable=files.intersection(previous.get(task,()))
            if not stable:
                continue
            import critic
            try:
                critic.discover(path,task,started,stable,time.time())
            except (sqlite3.Error,OSError,ValueError,RuntimeError):
                # Keep tracking local changes even when the review board is unavailable.
                pass
            known=set(db.execute("SELECT path,bytes,modified FROM file_observations WHERE task=?",(task,)))
            stable.difference_update(known)
            if not stable:
                continue
            try:
                similar_views(db,root,task,started,stable)
            except (sqlite3.Error,ImportError,OSError,ValueError):
                pass
            with db:
                db.execute("BEGIN IMMEDIATE")
                if not db.execute("SELECT 1 FROM runs WHERE task=? AND started=?",(task,started)).fetchone():
                    continue
                db.executemany("""INSERT INTO file_observations VALUES(?,?,?,?)
                    ON CONFLICT(task,path) DO UPDATE SET bytes=excluded.bytes,modified=excluded.modified
                    WHERE bytes<>excluded.bytes OR modified<>excluded.modified""",
                    [(task,*f) for f in stable])
                db.execute("""DELETE FROM file_observations WHERE task=? AND rowid NOT IN
                    (SELECT rowid FROM file_observations WHERE task=? ORDER BY modified DESC LIMIT 64)""",(task,task))
    return current


def monitor(path,root):
    previous={}
    while True:
        try:
            if path.is_file():
                previous=scan(path,root,previous)
        except (sqlite3.Error,OSError,RuntimeError,ValueError):
            previous={}
        time.sleep(12)

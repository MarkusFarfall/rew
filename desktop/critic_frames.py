"""Which exchange images the critic looks at, and the sheets built from them."""

import base64
import hashlib
import io
import json
import math
import re
import time
from pathlib import Path

LIMIT = 24
PER_SHEET = 4
REFERENCES = 6
MAX_BYTES = 32 * 1024**2
MAX_PIXELS = 100_000_000
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")
FILE_TAG_RE = re.compile(r"\[Файлы обменника:\s*([^\]]+)\]")


def valid(exch: Path, raw):
    """Return the normalised exchange name of a readable local image, or None."""
    import exchange

    if not isinstance(raw, str):
        return None
    norm = raw.strip().replace("\\", "/")
    if not norm or norm.startswith("/"):
        return None
    group, _, file = norm.rpartition("/")
    try:
        path = exchange.exchange_path(exch,norm)
    except (ValueError,OSError):
        return None
    try:
        if (
            path.suffix.lower() not in IMAGE_EXTS
            or path.is_symlink()
            or path.resolve() != path.absolute()
            or not path.is_file()
        ):
            return None
        st = path.stat()
        if st.st_nlink != 1 or not 0 < st.st_size <= MAX_BYTES:
            return None
    except OSError:
        return None
    return f"{group}/{file}" if group else file


def register(db, exch, task, names, role, restore=False):
    """Put images on the board. The time changes only when the content changes."""
    accepted = []
    if not isinstance(names, list):
        return accepted
    for raw in names:
        name = valid(exch, raw)
        if not name or name in accepted:
            continue
        try:
            st = (exch / name).stat()
            stamp = f"{st.st_size}:{st.st_mtime_ns}"
            row = db.execute(
                "SELECT sha,stamp FROM critic_frames WHERE task=? AND name=? AND role=?", (task, name, role)
            ).fetchone()
            sha = row["sha"] if row and row["stamp"] == stamp else hashlib.sha256((exch / name).read_bytes()).hexdigest()
        except OSError:
            continue
        if not row:
            db.execute(
                "INSERT INTO critic_frames(task,name,role,sha,stamp,added) VALUES(?,?,?,?,?,?)",
                (task, name, role, sha, stamp, time.time()),
            )
        elif row["sha"] != sha:
            db.execute(
                "UPDATE critic_frames SET sha=?,stamp=?,added=?,checked=NULL WHERE task=? AND name=? AND role=?",
                (sha, stamp, time.time(), task, name, role),
            )
        else:
            db.execute(
                "UPDATE critic_frames SET stamp=? WHERE task=? AND name=? AND role=?", (stamp, task, name, role)
            )
        if restore:
            db.execute(
                "UPDATE critic_frames SET excluded=0 WHERE task=? AND name=? AND role=?", (task, name, role)
            )
        accepted.append(name)
    return accepted


def refresh(db, exch, task):
    """Refresh only explicitly registered files. Never discover or submit unrelated images."""
    changed = []
    rows = db.execute("SELECT name,role,stamp,sha FROM critic_frames WHERE task=? AND excluded=0 ORDER BY added DESC LIMIT 96", (task,)).fetchall()
    for name, role, stamp, old in rows:
        try:
            if not valid(exch, name):
                continue
            st = (exch / name).stat()
            now = f"{st.st_size}:{st.st_mtime_ns}"
            if stamp == now or not 0 < st.st_size <= MAX_BYTES:
                continue
            with (exch / name).open("rb") as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
            if digest == old:
                db.execute("UPDATE critic_frames SET stamp=? WHERE task=? AND name=? AND role=?", (now, task, name, role))
            else:
                db.execute("UPDATE critic_frames SET sha=?,stamp=?,added=?,checked=NULL WHERE task=? AND name=? AND role=?",
                           (digest,now,time.time(),task,name,role))
                changed.append(name)
        except OSError:
            continue
    return changed


def _newest(rows, limit):
    seen, picked = set(), []
    for row in sorted(rows, key=lambda r: (r["added"], r["rowid"]), reverse=True):
        if row["sha"] not in seen:
            seen.add(row["sha"])
            picked.append(dict(name=row["name"], sha=row["sha"], added=row["added"]))
    return picked[:limit][::-1]


def fresh(db, task, limit=LIMIT):
    """Result frames whose content no check has seen yet."""
    rows = db.execute(
        """SELECT rowid,* FROM critic_frames WHERE task=? AND role='result' AND excluded=0 AND checked IS NULL
        AND sha NOT IN (SELECT sha FROM critic_frames WHERE task=? AND role='result' AND checked IS NOT NULL)""",
        (task, task),
    ).fetchall()
    return _newest(rows, limit)


def board(db, task, limit=LIMIT):
    rows = db.execute(
        "SELECT rowid,* FROM critic_frames WHERE task=? AND role='result' AND excluded=0", (task,)
    ).fetchall()
    return _newest(rows, limit)


def dialog_images(db, task, since=0):
    """Newest message first. The same bounded history feeds selection and discovery."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='messages'").fetchone():
        return
    for body, created in db.execute(
        "SELECT body,created FROM messages WHERE task=? AND kind NOT IN ('reply','progress','image') "
        "AND created>? ORDER BY seq DESC LIMIT 20", (task, since)
    ):
        for match in FILE_TAG_RE.finditer(body or ""):
            yield created, match.group(1).split(",")


def latest_photo(db, exch, task, since):
    for created, files in dialog_images(db, task, since):
        for raw in files:
            name = valid(exch, raw)
            if name and not db.execute(
                "SELECT 1 FROM critic_frames WHERE task=? AND name=? AND role='reference' AND excluded=1",
                (task, name)
            ).fetchone():
                return created
    return 0


def references(db, exch, task, data, limit=REFERENCES):
    """User references: files of the task spec, dialog attachments and manual additions."""
    spec = data.get("spec") if isinstance(data.get("spec"), dict) else {}
    named = [path for field in ("files", "refs") if isinstance(spec.get(field),list) for path in spec[field]]
    # Registration timestamps decide which originals survive the sheet limit.
    for _, files in reversed(list(dialog_images(db, task))):
        named.extend(files)
    register(db, exch, task, named, "reference")
    rows = db.execute(
        "SELECT rowid,* FROM critic_frames WHERE task=? AND role='reference' AND excluded=0", (task,)
    ).fetchall()
    return _newest(rows, limit)


def _load(path, size):
    from PIL import Image, ImageOps

    data = path.read_bytes()
    with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as im:
        if im.width * im.height > MAX_PIXELS:
            raise ValueError("too large")
        im.draft("RGB", (size[0] * 2, size[1] * 2))
        image = ImageOps.exif_transpose(im)
        image.thumbnail(size)
        if "A" in image.getbands() or "transparency" in image.info:
            rgba = image.convert("RGBA")
            image = Image.new("RGB", rgba.size, (68, 68, 72))
            image.paste(rgba, mask=rgba.getchannel("A"))
        else:
            image = image.convert("RGB")
    return image, hashlib.sha256(data).hexdigest()


def _sheet(cells, prefix, start):
    from PIL import Image, ImageDraw

    cols = min(3, math.ceil(math.sqrt(len(cells))))
    w, h = (800, 480) if len(cells) == 1 else (656, 398)
    sheet = Image.new("RGB", (w * cols, (h + 36) * math.ceil(len(cells) / cols)), (21, 22, 27))
    draw = ImageDraw.Draw(sheet)
    for index, (name, image) in enumerate(cells):
        x, y = index % cols * w, index // cols * (h + 36)
        image.thumbnail((w - 12, h - 8))
        sheet.paste(image, (x + (w - image.width) // 2, y + (h - image.height) // 2))
        label = name.rpartition("/")[2].encode("ascii", "replace").decode()[:44]
        draw.text((x + 10, y + h + 4), f"{prefix}{start + index}. {label}", fill="white")
    buf = io.BytesIO()
    sheet.save(buf, "JPEG", quality=87)
    return base64.b64encode(buf.getvalue()).decode()


def _web_sheet(cells,prefix,start):
    """Preserve mobile text. Pair mixed viewports side by side, stack two desktops."""
    from PIL import Image, ImageDraw
    vertical=sum(im.width+12 for _,im in cells)>1560
    if vertical:
        for _,im in cells:im.thumbnail((1260,734))
    widths=[im.width+12 for _,im in cells]
    heights=[im.height+32 for _,im in cells]
    size=(max(widths),sum(heights)) if vertical else (sum(widths),max(heights))
    sheet=Image.new("RGB",size,(21,22,27))
    draw=ImageDraw.Draw(sheet)
    x=y=0
    for i,(_,im) in enumerate(cells):
        sheet.paste(im,(x+6,y+3))
        draw.text((x+6,y+im.height+7),f"{prefix}{start+i}.",fill="white")
        if vertical:y+=heights[i]
        else:x+=widths[i]
    buf=io.BytesIO()
    sheet.save(buf,"JPEG",quality=91,subsampling=0)
    return base64.b64encode(buf.getvalue()).decode()


def sheets(exch, results, refs):
    """Return (jpeg sheets, used results, used references, skipped names)."""
    jpegs, skipped, used = [], [], []
    for rows, prefix in ((results, ""), (refs, "R")):
        cells, kept = [], []
        browser=any(row["name"].startswith("renders/web-") for row in rows)
        for row in rows:
            name = valid(exch, row["name"])
            try:
                if not name:
                    raise ValueError("missing")
                image, sha = _load(exch / name, (1260, 960) if browser else (788, 472))
                if min(image.size)<2 or all(lo==hi for lo,hi in image.getextrema()):
                    raise ValueError("empty preview")
                if row.get("sha") and sha != row["sha"]:
                    raise ValueError("Image changed since registration")
            except Exception:
                # A broken, vanished or absurd file must not sink the whole check.
                skipped.append(row["name"])
                continue
            cells.append((name, image))
            kept.append(dict(row, sha=sha))
        pack,limit=(_web_sheet,2) if browser else (_sheet,PER_SHEET)
        for start in range(0, len(cells), limit):
            jpegs.append(pack(cells[start:start+limit],prefix,start+1))
        used.append(kept)
    return jpegs, used[0], used[1], skipped


def comparison(exch, results, refs, pairs, regions):
    """One bounded, side-by-side detail sheet from images already in this request."""
    from PIL import Image, ImageDraw
    rows=[]
    for i,result in enumerate(results,1):
        name=result["name"]
        j=next((k for k,r in enumerate(refs,1) if not r.get("after") and r["name"]==pairs.get(name)),None)
        if not j:
            continue
        ref=refs[j-1]
        if ref["sha"]==result["sha"]:
            continue
        boxes=regions.get(name)
        if not (isinstance(boxes,list) and len(boxes)==2 and all(
            isinstance(b,list) and len(b)==4 and all(type(v) in (int,float) and 0<=v<=1 for v in b)
            and b[2]-b[0]>=.05 and b[3]-b[1]>=.05 for b in boxes)):
            boxes=[[0,0,1,1]]*2
        cells=[]
        for f,box in zip((result,ref),boxes):
            try:
                if not valid(exch,f["name"]):
                    break
                im,sha=_load(exch/f["name"],(1800,1800))
                if sha!=f["sha"]:
                    break
                rect=tuple(round(v*side) for v,side in zip(box,im.size*2))
                if rect[2]<=rect[0] or rect[3]<=rect[1]:
                    break
                im=im.crop(rect)
                im.thumbnail((600,580))
                cells.append(im)
            except (OSError,ValueError,Image.DecompressionBombError):
                break
        if len(cells)==2:
            rows.append((i,j,cells))
        if len(rows)>=2:
            break
    if not rows:
        return None
    sheet=Image.new("RGB",(1220,612*len(rows)),(21,22,27))
    draw=ImageDraw.Draw(sheet)
    for row,(i,j,cells) in enumerate(rows):
        for col,im in enumerate(cells):
            x,y=610*col,612*row
            draw.text((x+10,y+5),("FRAME "+str(i)) if not col else "R"+str(j),fill="white")
            sheet.paste(im,(x+(610-im.width)//2,y+26+(580-im.height)//2))
    buf=io.BytesIO()
    sheet.save(buf,"JPEG",quality=92)
    return base64.b64encode(buf.getvalue()).decode()


def detail_sheet(exch,results):
    """Only enlarge existing, selected, hash-matched imagery. No editor or renderer calls."""
    from PIL import Image, ImageDraw
    for i,f in enumerate(results,1):
        try:
            if not valid(exch,f["name"]):continue
            image,sha=_load(exch/f["name"],(2200,2200))
            if sha!=f["sha"] or max(image.size)<1000:continue
            w,h=image.size
            sheet=Image.new("RGB",(1280,1000),(21,22,27))
            draw=ImageDraw.Draw(sheet)
            for j in range(4):
                x,y=j%2,j//2
                l,t=round(x*w*.44),round(y*h*.44)
                tile=image.crop((l,t,w if x else w-round(w*.44),h if y else h-round(h*.44)))
                tile.thumbnail((636,470))
                draw.text((x*640+8,y*500+4),f"DETAIL FRAME {i} / {('TL','TR','BL','BR')[j]}",fill="white")
                sheet.paste(tile,(x*640+(640-tile.width)//2,y*500+24+(470-tile.height)//2))
            buf=io.BytesIO()
            sheet.save(buf,"JPEG",quality=92)
            return base64.b64encode(buf.getvalue()).decode()
        except (OSError,ValueError,Image.DecompressionBombError):
            continue

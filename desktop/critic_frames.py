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


def references(db, exch, task, data, limit=REFERENCES):
    """User references: files of the task spec, dialog attachments and manual additions."""
    spec = data.get("spec") if isinstance(data.get("spec"), dict) else {}
    named = [path for field in ("files", "refs") if isinstance(spec.get(field),list) for path in spec[field]]
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='messages'").fetchone():
        for (body,) in db.execute(
            "SELECT body FROM messages WHERE task=? AND kind NOT IN ('reply','progress','image') ORDER BY seq DESC LIMIT 20",
            (task,),
        ).fetchall():
            for match in FILE_TAG_RE.finditer(body or ""):
                named.extend(match.group(1).split(","))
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


def sheets(exch, results, refs):
    """Return (jpeg sheets, used results, used references, skipped names)."""
    jpegs, skipped, used = [], [], []
    for rows, prefix in ((results, ""), (refs, "R")):
        cells, kept = [], []
        for row in rows:
            name = valid(exch, row["name"])
            try:
                if not name:
                    raise ValueError("missing")
                image, sha = _load(exch / name, (788, 472))
                if row.get("sha") and sha != row["sha"]:
                    raise ValueError("Image changed since registration")
            except Exception:
                # A broken, vanished or absurd file must not sink the whole check.
                skipped.append(row["name"])
                continue
            cells.append((name, image))
            kept.append(dict(row, sha=sha))
        for start in range(0, len(cells), PER_SHEET):
            jpegs.append(_sheet(cells[start : start + PER_SHEET], prefix, start + 1))
        used.append(kept)
    return jpegs, used[0], used[1], skipped

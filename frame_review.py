"""Read-only review of explicitly selected exchange images. Runs on the PC."""

import base64
import hashlib
import io
import math
import threading
from pathlib import Path

REVIEW_LOCK = threading.BoundedSemaphore(1)


def review(root, names):
    import exchange

    try:
        from PIL import Image, ImageChops, ImageDraw, ImageOps, ImageStat
    except ImportError:
        raise ValueError(
            "Use Bridge Studio 4.1 or install Pillow on the bridge PC"
        ) from None
    if not isinstance(names, list) or not 1 <= len(names) <= 12:
        raise ValueError("Select 1–12 images")
    with REVIEW_LOCK:
        cols = min(3, math.ceil(math.sqrt(len(names))))
        w, h = (800, 480) if cols == 1 else (512, 320)
        sheet = Image.new(
            "RGB", (w * cols, (h + 36) * math.ceil(len(names) / cols)), (21, 22, 27)
        )
        draw = ImageDraw.Draw(sheet)
        results = []
        seen = {}
        reference = None
        pixels = 0
        for index, name in enumerate(names):
            if not isinstance(name, str):
                raise ValueError("Invalid image name")
            group, _, file = name.rpartition("/")
            if (
                (group and group not in exchange.FOLDERS)
                or name.startswith("/")
                or not exchange.valid(file)
            ):
                raise ValueError("Invalid exchange image path")
            path = root / group / file
            if (
                path.resolve() != path.absolute()
                or not path.is_file()
                or path.stat().st_nlink != 1
                or path.stat().st_size > 32 * 1024**2
                or path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp")
            ):
                raise ValueError("Expected a local PNG, JPEG or WebP up to 32 MiB")
            data = path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            try:
                with Image.open(
                    io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"]
                ) as im:
                    pixels += im.width * im.height
                    if im.width * im.height > 20000000 or pixels > 80000000:
                        raise ValueError("Split review into smaller images or groups")
                    image = ImageOps.exif_transpose(im)
            except (Image.DecompressionBombError, OSError) as exc:
                raise ValueError("Cannot decode " + file) from exc
            row = dict(index=index + 1, name=name, size=list(image.size), sha256=digest)
            if digest in seen:
                row["duplicate_of"] = seen[digest]
            seen[digest] = index + 1
            if "A" in image.getbands() or "transparency" in image.info:
                rgba = image.convert("RGBA")
                a = rgba.getchannel("A")
                row["alpha"] = dict(
                    range=list(a.getextrema()),
                    mean=round(ImageStat.Stat(a).mean[0], 2),
                    center=a.getpixel((a.width // 2, a.height // 2)),
                )
                image = Image.new("RGB", rgba.size, (68, 68, 72))
                image.paste(rgba, mask=a)
                del rgba, a
            else:
                image = image.convert("RGB")
            image.thumbnail((w - 12, h - 8))
            sample = image.resize((96, 64))
            stats = ImageStat.Stat(sample.convert("L"))
            row.update(luma=round(stats.mean[0], 1), low_contrast=stats.stddev[0] < 3)
            if reference is None:
                reference = sample
            elif row["size"] == results[0]["size"]:
                diff = ImageChops.difference(reference, sample)
                row["mean_rgb_delta_vs_first"] = round(
                    sum(ImageStat.Stat(diff).mean) / 3, 2
                )
            x = index % cols * w
            y = index // cols * (h + 36)
            sheet.paste(
                image, (x + (w - image.width) // 2, y + (h - image.height) // 2)
            )
            label = file.encode("ascii", "replace").decode()[:44]
            draw.text(
                (x + 10, y + h + 4),
                f"{index + 1}. {label}   {row['size'][0]}x{row['size'][1]}",
                fill="white",
            )
            results.append(row)
        buf = io.BytesIO()
        sheet.save(buf, "JPEG", quality=87)
        return dict(frames=results, jpeg=base64.b64encode(buf.getvalue()).decode())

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
            "Use Bridge Studio 4.2 or install Pillow on the bridge PC"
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
            path = exchange.exchange_path(root,name)
            file = path.name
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
                    if im.width * im.height > 20000000:
                        raise ValueError(f"{file} exceeds 20 MP. Use a smaller preview or file get for the original.")
                    if pixels > 80000000:
                        raise ValueError(f"Sheet exceeds 80 MP. Split after image {index} and request the remaining images separately.")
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


def transform(root,args):
    import exchange
    try:
        from PIL import Image, ImageChops, ImageOps, ImageStat
    except ImportError:
        raise ValueError("Install Pillow on the bridge PC or use Studio") from None
    if not isinstance(args,list) or not all(isinstance(x,str) for x in args) or not (
        (args[:1]==["crop"] and len(args)==6) or (args[:1]==["diff"] and len(args)==3)):
        raise ValueError("image crop OUT.jpg FILE X Y WIDTH HEIGHT | image diff OUT.jpg A B")
    def load(name):
        path=exchange.exchange_path(root,name)
        if not path.is_file() or path.resolve()!=path.absolute() or path.stat().st_nlink!=1 or path.stat().st_size>32*1024**2:
            raise ValueError("Expected exchange image up to 32 MiB")
        with Image.open(path,formats=["PNG","JPEG","WEBP"]) as im:
            if im.width*im.height>20000000:
                raise ValueError("Image exceeds 20 MP")
            return ImageOps.exif_transpose(im).convert("RGB")
    with REVIEW_LOCK:
        im=load(args[1])
        row=dict(size=list(im.size),name=args[1])
        if args[0]=="crop":
            x,y,w,h=map(int,args[2:])
            if min(x,y)<0 or min(w,h)<1 or x+w>im.width or y+h>im.height:
                raise ValueError("Crop outside image")
            im=im.crop((x,y,x+w,y+h))
        else:
            other=load(args[2])
            if im.size!=other.size:
                raise ValueError("Diff requires matching dimensions")
            im=ImageChops.difference(im,other)
            row.update(other=args[2],mean_rgb_difference=ImageStat.Stat(im).mean,changed_box=im.getbbox())
        im.thumbnail((1600,1600))
        out=io.BytesIO()
        im.save(out,"JPEG",quality=88)
        return dict(jpeg=base64.b64encode(out.getvalue()).decode(),frames=[row])

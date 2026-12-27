from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path("target/release")
with ZipFile("release/Bridge-Studio-5.3.3-Portable.zip", "w", ZIP_DEFLATED) as out:
    out.write(root / "bridge-studio.exe", "Bridge Studio/Bridge Studio.exe")
    out.writestr("Bridge Studio/portable.flag", "1")
    out.write("README.md", "Bridge Studio/README.md")
    for path in sorted(Path("binaries").rglob("*")):
        if path.is_file():
            assert path.name not in (
                ".env",
                "CONNECT.txt",
                "projects.sqlite3",
                "bridge.config.json",
            )
            out.write(path, "Bridge Studio/" + path.as_posix())

# Publish alongside both packages for clients without access to api.github.com.
import hashlib
import json
from studio_updates import CURRENT
assets = []
for suffix in ("Portable.zip", "Setup.exe"):
    file = Path("release") / f"Bridge-Studio-{CURRENT}-{suffix}"
    with file.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    assets.append(dict(name=file.name, size=file.stat().st_size, state="uploaded", digest="sha256:"+digest))
Path("release/studio-update.json").write_text(json.dumps(dict(tag_name="studio-v"+CURRENT, draft=False, prerelease=False, assets=assets)),encoding="utf8")

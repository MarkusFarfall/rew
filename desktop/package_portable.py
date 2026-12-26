from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path("target/release")
with ZipFile("release/Bridge-Studio-1.0.0-Portable.zip", "w", ZIP_DEFLATED) as out:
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

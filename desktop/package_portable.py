from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

import sys
import hashlib
import re

root = Path("target/release")
agent = Path("binaries/agent/mcp-agent-v12.26.zip")
digest = hashlib.sha256(agent.read_bytes()).hexdigest()
ui, = Path("web/assets").glob("index-*.js")
archives = {name for chunk in ui.parent.glob("*.js")
            for name in re.findall(r"mcp-agent-v[\d.]+\.zip",chunk.read_text("utf8"))}
if archives != {agent.name}:
    raise RuntimeError(f"Studio UI must reference only {agent.name}. Found {sorted(archives)}")
if ui.name.encode() not in (root/"bridge-studio.exe").read_bytes() or digest not in ui.read_text("utf8"):
    raise RuntimeError("Rebuild Studio UI and EXE with the current agent checksum before packaging")

preview = "--preview" in sys.argv
output = Path("release/Bridge-Studio-7.3.2-Portable.zip")
if preview:
    output = output.with_name("Bridge-Studio-7.3.2-Preview.zip")
with ZipFile(output, "w", ZIP_DEFLATED) as out:
    out.write(root / "bridge-studio.exe", "Bridge Studio/Bridge Studio.exe")
    out.writestr("Bridge Studio/portable.flag", "1")
    out.write("README.md", "Bridge Studio/README.md")
    out.write("../docs/WEB-PROMPTS-2026.md", "Bridge Studio/WEB-PROMPTS-2026.md")
    for name in ("PROMPT-PROJECTS.md","PROMPT-AIR-3D.md"):
        out.write("../docs/"+name,"Bridge Studio/"+name)
    if preview:
        out.writestr("Bridge Studio/PREVIEW.txt", "Тестовая сборка. Распакуйте в новую папку. Закройте другие копии Studio перед запуском. Приложите binaries/agent/mcp-agent-v12.26.zip к чату с агентом. До публикации ссылка из задания недоступна.")
    for path in sorted(Path("binaries").rglob("*")):
        if path.is_file():
            assert path.name not in (
                ".env",
                "CONNECT.txt",
                "projects.sqlite3",
                "bridge.config.json",
            )
            out.write(path, "Bridge Studio/" + path.as_posix())

if preview:
    print(output)
    sys.exit(0)

# Publish alongside both packages for clients without access to api.github.com.
import json
from studio_updates import CURRENT
assets = []
for suffix in ("Portable.zip", "Setup.exe"):
    file = Path("release") / f"Bridge-Studio-{CURRENT}-{suffix}"
    with file.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    assets.append(dict(name=file.name, size=file.stat().st_size, state="uploaded", digest="sha256:"+digest))
Path("release/studio-update.json").write_text(json.dumps(dict(tag_name="studio-v"+CURRENT, draft=False, prerelease=False, assets=assets)),encoding="utf8")

"""Build the agent-only bundle from the pinned, clean full ZIP, never a live bridge folder."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
FULL = ROOT / "mcp-bridge-kit-v6.3.zip"
AGENT = ROOT / "mcp-agent-v6.4.zip"
PREFIX = "mcp-bridge-kit-v6/mcp-bridge/"
BRIEF = """# MCP Agent 6.4 вЂ” Python 3.10+, standard library

Extract into a new private directory. Work from the directory containing this file and mcp.py.
The Windows bridge runs separately on the user's PC. Do not start a proxy or install an editor here.
Offline: python3 mcp.py skills --json or python3 mcp.py check-skills NAME ...
Online: python3 mcp.py connect - (send only MCP-CONNECT on standard input).
Do not include the connection line in task.txt, shell history, reports or artifacts.
The client creates local state including .env. Never share or re-zip this working directory.
Deliver only requested outputs from a separate location. Use a fresh extraction for each user.
Single editor: add --backend blender or --backend unity to each online command, including connect.
For independent Unity reads use batch --unity @reads.json (one batch_execute request, no fallback replay).\nUse a JSON array of objects with tool and arguments. Use batch --serial @steps.json for ordered calls. A failure stops subsequent steps, without rollback.
Use qc for a Blender summary without writing reports. Only use qc --report when saving is allowed.
Simulation sampling is opt-in via qc --simulate. QC may sample animation frames; use scene for strict observation.
For exec, create steps/ as needed and pass the task text alone via --prompt.

"""


def build():
    if sha256(FULL.read_bytes()).hexdigest() != "f7ac8152dd07e61b7743953bc9a89041064b32c2fd9707f5cdef1495ebd19576":
        raise ValueError("Unexpected source archive")
    with ZipFile(FULL) as src:
        files = {name[len(PREFIX):]: src.read(name) for name in src.namelist()
                 if name.startswith(PREFIX + "skills/") and not name.endswith("/")}
        files["mcp.py"] = (ROOT / "mcp.py").read_bytes().replace(b"\r\n", b"\n")
        brief = src.read(PREFIX + "AGENT_BRIEF.md").decode("utf8")
        files["AGENT_BRIEF.md"] = (BRIEF + brief[brief.index("## Connect"):]).encode("utf8")
    assert sum(k.endswith("/SKILL.md") for k in files) == 120
    with ZipFile(AGENT, "w") as archive:
        for name in sorted(files):
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, files[name], compress_type=ZIP_DEFLATED, compresslevel=9)
    print(AGENT.name, AGENT.stat().st_size, sha256(AGENT.read_bytes()).hexdigest())


if __name__ == "__main__":
    build()

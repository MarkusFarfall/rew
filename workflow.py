"""Short client workflows. Editor changes are never replayed on timeout."""

from pathlib import Path
import json
import re
import tempfile
import time
import zipfile

AUDIT = """
import bpy,json,math
sc=bpy.context.scene
meshes=[o for o in sc.objects if o.type=='MESH']
heavy=sorted(((len(o.data.polygons),o.name) for o in meshes),reverse=True)
missing=[im.name for im in bpy.data.images if im.source=='FILE' and im.filepath and not im.packed_file and not __import__('os').path.isfile(bpy.path.abspath(im.filepath,library=im.library))]
empty=[o.name for o in meshes if not o.data.polygons]
invalid=[o.name for o in meshes if not all(math.isfinite(x) for row in o.matrix_world for x in row)]
print(json.dumps(dict(file=bpy.data.filepath,dirty=bpy.data.is_dirty,scene=sc.name,objects=len(sc.objects),meshes=len(meshes),faces_by_object=sum(x[0] for x in heavy),largest=heavy[:10],missing_files=len(missing),examples=missing[:12],empty=empty[:10],invalid_transform=invalid[:10]),ensure_ascii=False))
"""


def archive(path, names):
    if not names:
        raise ValueError("Select generated scripts explicitly")
    seen = set()
    with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED) as z:
        for name in names:
            p = Path(name)
            if (
                not p.is_file()
                or p.is_symlink()
                or p.suffix.lower()
                not in {".cs", ".py", ".shader", ".hlsl", ".compute", ".gdshader"}
                or p.name.casefold() in seen
                or p.name.startswith(".")
                or "\\" in p.name
            ):
                raise ValueError("Expected distinct generated script filenames only")
            data = p.read_text("utf-8-sig")
            if re.search(
                r"(?i)MCP-CONNECT|BRIDGE_TOKEN|(?:api[_-]?key|password|token)\s*[:=]\s*['\"]?[\w.-]{6,}",
                data,
            ):
                raise ValueError("Remove embedded credentials before upload")
            seen.add(p.name.casefold())
            z.write(p, p.name)


def ready(ws, seconds, failed):
    if not 1 <= seconds <= 300:
        raise ValueError("Choose 1–300 seconds")
    deadline = time.monotonic() + seconds
    while True:
        response = ws.client("unity").rpc(
            "resources/read", {"uri": "mcpforunity://editor/state"}
        )
        if failed(response):
            raise ValueError("Unity state unavailable")
        items = response.get("contents") or []
        if not items:
            raise ValueError("Missing Unity editor state")
        state = json.loads(items[0]["text"])
        state = state.get("data", state)
        advice = state.get("advice") or {}
        ok = advice.get("ready_for_tools", state.get("ready_for_tools"))
        if ok is None:
            raise ValueError(
                "Unknown readiness schema. Inspect resource mcpforunity://editor/state"
            )
        if ok is True and not (state.get("staleness") or {}).get("is_stale"):
            return
        if time.monotonic() >= deadline:
            raise ValueError(
                "Unity still busy or state stale. Inspect before retrying edits."
            )
        time.sleep(2)


def run(ws, scope, cmd, args, show, failed, upload, folder=None, download=None):
    if scope and cmd in ("blender", "unity") and cmd != scope:
        raise ValueError("Editor outside selected scope")
    if cmd == "unity" and args[:1] == ["pull"] and len(args) >= 3:
        import secrets

        dest = Path(args[1])
        if dest.suffix.lower() != ".zip" or dest.exists():
            raise ValueError("Choose a new local ZIP path")
        remote = "exports/sources-" + secrets.token_hex(10) + ".zip"
        code = pull_code(args[2:], Path(folder()).as_posix() + "/" + remote)
        print("Exchange:", remote, flush=True)
        if not show(ws.call("unity.execute_code", dict(action="execute", code=code))):
            raise SystemExit(1)
        download(remote, str(dest))
        with zipfile.ZipFile(dest) as z:
            if sorted(z.namelist()) != sorted(args[2:]) or z.testzip():
                raise ValueError("Archive contents differ from selection")
        return
    if cmd == "sources" and len(args) >= 2:
        if not re.fullmatch(r"[\w-]{1,100}\.zip", args[0]):
            raise ValueError("Use a unique versioned NAME.zip")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / args[0]
            archive(path, args[1:])
            return upload(path)
    if cmd == "blender" and args == ["audit"]:
        result = ws.blender_code(AUDIT)
    elif (
        cmd == "blender"
        and args[:1] == ["run"]
        and (len(args) == 2 or len(args) == 4 and args[2] == "--prompt")
    ):
        result = ws.blender_code(
            Path(args[1]).read_text("utf-8-sig"), args[3] if len(args) == 4 else ""
        )
    elif cmd == "unity" and args[:1] == ["run"] and len(args) == 2:
        code = Path(args[1]).read_text("utf-8-sig")
        if len(code.encode("utf-16-le")) > 100000:
            raise ValueError(
                "Unity snippet exceeds 50,000 characters. Split into verified stages."
            )
        result = ws.call("unity.execute_code", dict(action="execute", code=code))
    elif cmd == "unity" and args[:1] == ["wait-ready"] and len(args) <= 2:
        ready(ws, int(args[1]) if len(args) == 2 else 90, failed)
        return print(
            "Unity reports ready for tools. Check the console for compilation errors."
        )
    elif (
        cmd == "project" and args == ["inspect"] or cmd == "unity" and args == ["check"]
    ):
        calls = []
        if cmd == "project" and scope != "unity":
            calls.append(("blender", lambda: ws.blender_code(AUDIT)))
        if scope != "blender":
            calls.extend(
                [
                    (
                        "scene",
                        lambda: ws.call("unity.manage_scene", {"action": "get_active"}),
                    ),
                    (
                        "console",
                        lambda: ws.call(
                            "unity.read_console",
                            {
                                "action": "get",
                                "types": ["error", "warning"],
                                "count": 12,
                            },
                        ),
                    ),
                ]
            )
        errors = []
        for label, request in calls:
            print("#", label)
            try:
                if not show(request()):
                    errors.append(label)
            except Exception as exc:
                print(str(exc)[:300])
                errors.append(label)
        if errors:
            raise ValueError("Incomplete inspection: " + ", ".join(errors))
        return
    else:
        raise ValueError("See mcp.py --help for workflow commands")
    if not show(result):
        raise SystemExit(1)


def pull_code(files, target):
    if not 1 <= len(files) <= 128 or len(set(f.casefold() for f in files)) != len(
        files
    ):
        raise ValueError("Select 1–128 distinct files")
    for f in files:
        if (
            not re.fullmatch(
                r"Assets/(?:[\w-][\w .-]*/)*[\w-][\w .-]*\.(cs|shader|hlsl|compute|json)",
                f,
            )
            or len(f) > 250
            or any(s.endswith((" ", ".")) for s in f.split("/"))
        ):
            raise ValueError(
                "Only explicit project source paths under Assets/ are supported"
            )
    names = ",".join(json.dumps(f, ensure_ascii=False) for f in files)
    return (
        """
var root = System.IO.Path.GetDirectoryName(UnityEngine.Application.dataPath);
var names = new string[]{"""
        + names
        + """};
long bytes=0;
foreach(var name in names) {
    var p=root;
    foreach(var part in name.Split('/')) {
        p=System.IO.Path.Combine(p,part);
        if ((System.IO.File.GetAttributes(p)&System.IO.FileAttributes.ReparsePoint)!=0)
            throw new System.IO.IOException("Link in source path");
    }
    bytes+=new System.IO.FileInfo(p).Length;
    if(bytes>33554432) throw new System.IO.IOException("Split into smaller archives");
}
using(var stream=new System.IO.FileStream("""
        + json.dumps(target, ensure_ascii=False)
        + """, System.IO.FileMode.CreateNew))
using(var zip=new System.IO.Compression.ZipArchive(stream,System.IO.Compression.ZipArchiveMode.Create)) {
    foreach(var name in names)
    using(var src=System.IO.File.OpenRead(System.IO.Path.Combine(root,name)))
    using(var dest=zip.CreateEntry(name).Open()) src.CopyTo(dest);
}
return names.Length+" files, bytes "+bytes;
"""
    )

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
    delay = 1.5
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
        time.sleep(min(delay, max(0, deadline - time.monotonic())))
        delay = min(8, delay * 1.6)


def run(
    ws, scope, cmd, args, show, failed, upload, folder=None, download=None, review=None
):
    if scope and cmd in ("blender", "unity") and cmd != scope:
        raise ValueError("Editor outside selected scope")
    if cmd == "unity" and args[:1] == ["inspect-objects"] and len(args) == 3:
        import object_review

        query = json.loads(
            Path(args[2][1:]).read_text("utf-8-sig")
            if args[2].startswith("@")
            else args[2]
        )
        return object_review.capture(
            ws, args[1], query, folder, review, response_data, failed
        )
    if cmd == "unity" and args[:1] in (["tests"], ["test-result"]):
        if len(args) < 2:
            raise ValueError("Provide EditMode, PlayMode or a job ID")
        if args[0] == "tests":
            if args[1] not in ("EditMode", "PlayMode"):
                raise ValueError("Use EditMode or PlayMode")
            ready(ws, 90, failed)
            spec = {"mode": args[1], "include_failed_tests": True}
            if args[2:]:
                spec["test_names"] = args[2:]
            start = ws.call("unity.run_tests", spec)
            data = response_data(start, failed)
            job = data.get("job_id") if isinstance(data, dict) else None
            if not job:
                show(start)
                raise ValueError(
                    "Job ID unavailable. Check Unity before repeating tests."
                )
            print("Resume with unity test-result " + str(job), flush=True)
        else:
            job = args[1]
        result = ws.call(
            "unity.get_test_job",
            dict(job_id=job, wait_timeout=30, include_failed_tests=True),
        )
        if not show(result):
            raise SystemExit(1)
        data = response_data(result, failed)
        state = str(data.get("status", "")).lower() if isinstance(data, dict) else ""
        if state not in ("succeeded", "completed", "success", "passed"):
            raise ValueError(
                "No completed result. Check job status before starting a new test."
            )
        summary = (data.get("result") or {}).get("summary") or data.get("summary") or {}
        if (
            summary.get("failed")
            or summary.get("failed_count")
            or summary.get("failedCount")
        ):
            raise SystemExit(1)
        if not summary or not any(
            summary.get(k) for k in ("passed", "passedCount", "passed_count")
        ):
            raise ValueError(
                "No passing tests confirmed. Inspect the returned summary."
            )
        return
    if cmd == "unity" and len(args)==2 and args[0] in ("push","guard","restore"):
        import unity_delivery
        ready(ws,90,failed)
        return unity_delivery.run(ws,args,folder,upload,response_data,failed)
    if cmd == "unity" and args[:1] == ["build"] and len(args) >= 3:
        return build_once(ws, args[1], args[2:], failed)
    if cmd=="unity" and args[:1] in (["review"],["clean"]):
        import pipeline
        ready(ws,90,failed)
        if args[0]=="clean": return pipeline.clean(ws,response_data,failed)
        if len(args)<2: raise ValueError("unity review NEW.jpg [camera ...]")
        args=["shots",args[1],*(args[2:] or pipeline.cameras(ws,response_data,failed))]
    if cmd == "unity" and args[:1] == ["shots"] and len(args) >= 3:
        import secrets

        dest = Path(args[1])
        if (
            dest.exists()
            or dest.suffix.lower() not in (".jpg", ".jpeg")
            or not dest.parent.is_dir()
        ):
            raise ValueError("Choose a fresh local .jpg path in an existing folder")
        prefix = "renders/cam-" + secrets.token_hex(8)
        names = [prefix + "-" + str(i + 1) + ".jpg" for i in range(len(args) - 2)]
        base = folder().replace(chr(92), "/")
        code = camera_code(args[2:], [base + "/" + n for n in names])
        print(json.dumps(dict(zip(names, args[2:])), ensure_ascii=False), flush=True)
        if not show(ws.call("unity.execute_code", dict(action="execute", code=code))):
            raise SystemExit(1)
        return review(str(dest), names)
    if cmd == "unity" and args[:1] == ["pull"] and len(args) >= 3:
        import secrets

        dest = Path(args[1])
        if dest.suffix.lower() != ".zip" or dest.exists():
            raise ValueError("Choose a new local ZIP path")
        remote = "exports/sources-" + secrets.token_hex(10) + ".zip"
        code = pull_code(args[2:], folder().replace(chr(92), "/") + "/" + remote)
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


def response_data(result, failed):
    if failed(result):
        detail=result.get("structuredContent") or {}
        if not detail:
            text=next((x.get("text","") for x in result.get("content",[]) if x.get("type")=="text"),"")
            try:
                detail=json.loads(text)
            except ValueError:
                detail={"message":text}
        reason="Unity tool error"
        if isinstance(detail,dict):
            reason=str(detail.get("message") or detail.get("error") or reason)
            data=detail.get("data")
            if isinstance(data,dict) and data.get("errors"):
                reason+=" "+str(data["errors"])
        if re.search(r"(?i)bearer|token|password|MCP-CONNECT|api.key|https?://",reason):
            reason="Unity tool error (sensitive details omitted)"
        raise ValueError(reason[:700]+" — Inspect the console and project before repeating changes.")
    value = result.get("structuredContent")
    if value is None:
        text = next(
            (
                x.get("text")
                for x in result.get("content", [])
                if x.get("type") == "text"
            ),
            None,
        )
        if not text:
            raise ValueError("No Unity response")
        value = json.loads(text)
    if isinstance(value, dict):
        value = value.get("data", value)
    return value


def file_probe(paths):
    if not 1 <= len(paths) <= 12 or len(set(paths)) != len(paths):
        raise ValueError("Specify 1–12 distinct expected output files")
    for p in paths:
        if (
            not re.fullmatch(
                r"Assets/(?:[\w-][\w .-]*/)*[\w-][\w .-]*\.(unity|prefab|asset|mat|fbx|json|txt|xml)",
                p,
            )
            or len(p) > 250
        ):
            raise ValueError("Expected project-relative output files in Assets/")
    return (
        """
var rows = new System.Collections.Generic.List<string>();
foreach (var name in new string[]{"""
        + ",".join(json.dumps(p, ensure_ascii=False) for p in paths)
        + """}) {
    var p=System.IO.Path.GetDirectoryName(UnityEngine.Application.dataPath);
    foreach(var part in name.Split('/')) {
        p=System.IO.Path.Combine(p,part);
        if((System.IO.Directory.Exists(p) || System.IO.File.Exists(p)) &&
            (System.IO.File.GetAttributes(p)&System.IO.FileAttributes.ReparsePoint)!=0)
            throw new System.IO.IOException("Link in project path");
    }
    var info=new System.IO.FileInfo(p);
    rows.Add(info.Exists ? info.Length.ToString()+":"+info.LastWriteTimeUtc.Ticks.ToString() : "0:0");
}
return string.Join("|", rows.ToArray());
"""
    )


def build_once(ws, menu, paths, failed):
    if not menu.strip() or "\n" in menu:
        raise ValueError("Supply the exact project build menu path")
    probe = file_probe(paths)

    def snapshot():
        result = response_data(
            ws.call("unity.execute_code", dict(action="execute", code=probe)), failed
        )
        rows = result.get("result", "").split("|") if isinstance(result, dict) else []
        if len(rows) != len(paths) or not all(
            re.fullmatch(r"\d+:\d+", r) for r in rows
        ):
            raise ValueError("Could not verify project output metadata")
        return rows

    def errors():
        rows = response_data(
            ws.call(
                "unity.read_console", {"action": "get", "types": ["error"], "count": 30}
            ),
            failed,
        )
        if not isinstance(rows, list):
            raise ValueError("Console unavailable")
        return [json.dumps(row, ensure_ascii=False, sort_keys=True) for row in rows]

    ready(ws, 90, failed)
    before = snapshot()
    previous = errors()
    print(
        json.dumps(
            dict(
                menu=menu,
                baseline=dict(zip(paths, before)),
                warning="Dispatch once. Inspect on timeout.",
            )
        ),
        flush=True,
    )
    try:
        accepted = ws.call("unity.execute_menu_item", {"menu_path": menu})
        if failed(accepted):
            raise ValueError("Menu request was not confirmed")
        ready(ws, 90, failed)
        after = snapshot()
        # A menu may queue work for the next editor tick. Never submit twice.
        deadline = time.monotonic() + 12
        while (
            any(a == b or a.startswith("0:") for a, b in zip(after, before))
            and time.monotonic() < deadline
        ):
            time.sleep(2)
            ready(ws, 30, failed)
            after = snapshot()
        latest = errors()
    except Exception as exc:
        raise ValueError(
            "Build outcome uncertain. Inspect editor and files before retrying. "
            + str(exc)[:240]
        ) from exc
    from collections import Counter

    new = list((Counter(latest) - Counter(previous)).elements())
    changed = [
        p for p, a, b in zip(paths, after, before) if a != b and not a.startswith("0:")
    ]
    report = dict(
        updated=changed,
        unconfirmed=[p for p in paths if p not in changed],
        sampled_errors=len(latest),
        new_errors=[e[:500] for e in new[:5]],
        evidence="File sizes/timestamps and recent console only. Check behavior in Play.",
    )
    print(json.dumps(report, ensure_ascii=False))
    if new or report["unconfirmed"]:
        raise SystemExit(1)


def camera_code(names, paths):
    if (
        not 1 <= len(names) <= 8
        or len(set(names)) != len(names)
        or len(paths) != len(names)
        or any(not n.strip() or len(n) > 160 for n in names)
    ):
        raise ValueError("Choose 1–8 distinct active camera names")

    def strings(values):
        return (
            "new string[]{"
            + ",".join(json.dumps(x, ensure_ascii=False) for x in values)
            + "}"
        )

    return (
        """
var names="""
        + strings(names)
        + """;
var files="""
        + strings(paths)
        + """;
var cameras=new System.Collections.Generic.List<UnityEngine.Camera>();
foreach(var name in names) {
    var matches=System.Array.FindAll(UnityEngine.Camera.allCameras,c=>c.name==name);
    if(matches.Length!=1) throw new System.Exception("Expected one active camera: "+name);
    cameras.Add(matches[0]);
}
for(int i=0;i<cameras.Count;i++) {
    var cam=cameras[i];
    var prev=cam.targetTexture;
    var active=UnityEngine.RenderTexture.active;
    var target=UnityEngine.RenderTexture.GetTemporary(960,540,24);
    UnityEngine.Texture2D pixels=null;
    try {
        cam.targetTexture=target;
        cam.Render();
        UnityEngine.RenderTexture.active=target;
        pixels=new UnityEngine.Texture2D(960,540,UnityEngine.TextureFormat.RGB24,false);
        pixels.ReadPixels(new UnityEngine.Rect(0,0,960,540),0,0);
        pixels.Apply();
        var data=UnityEngine.ImageConversion.EncodeToJPG(pixels,89);
        using(var file=new System.IO.FileStream(files[i],System.IO.FileMode.CreateNew))file.Write(data,0,data.Length);
    } finally {
        cam.targetTexture=prev;
        UnityEngine.RenderTexture.active=active;
        UnityEngine.RenderTexture.ReleaseTemporary(target);
        if(pixels!=null) UnityEngine.Object.DestroyImmediate(pixels);
    }
}
return cameras.Count+" camera images";
"""
    )

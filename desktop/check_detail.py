"""Run from the repo root in a fresh Blender process with -b --factory-startup --disable-autoexec --python-exit-code 1 --python desktop/check_detail.py.
Use a temporary scene for a regression check of the actual shipped agent. Never opens a project or calls a provider.
"""
import contextlib
import io
import json
import math
import sys
import tempfile
from pathlib import Path

import bpy

if not bpy.app.background or bpy.data.filepath or "--factory-startup" not in sys.argv:
    raise RuntimeError("Start a separate background Blender with --factory-startup and no input file")
bundle, = (Path(__file__).resolve().parent / "binaries/agent").glob("mcp-agent-v*.zip")
sys.path.insert(0, str(bundle))
import inspect_blender

bpy.ops.wm.read_factory_settings(use_empty=True)


def block(name, dimensions):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 1))
    item = bpy.context.object
    item.name = name
    item.dimensions = dimensions
    return item


block("Panel", (1, .03, .43))
latch = block("Latch", (.095, .03, .45))
bpy.ops.object.text_add(location=(0, -.023, 1), rotation=(math.pi / 2, 0, 0))
glyph = bpy.context.object
glyph.name = "Mark"
glyph.data.body = "A 123 B"
glyph.data.size = .24
glyph.data.align_x = glyph.data.align_y = "CENTER"
glyph.data.extrude = .002

with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp).resolve()
    (folder / "renders").mkdir()
    baseline=None
    for index, (mode, y) in enumerate([("in front", -.067), ("behind", .067), ("intersecting", -.025)]):
        latch.location.y = y
        bpy.context.view_layer.update()
        output = io.StringIO()
        script = inspect_blender.detail_code(folder, f"detail-{index:016x}", "Mark", "-y")
        with contextlib.redirect_stdout(output):
            exec(script, {})
        report = json.loads(output.getvalue())
        assert (folder / report["file"]).read_bytes().startswith(b"\x89PNG")
        assert ("Latch" in report["crossing_candidates"]) == (mode == "intersecting")
        direct, angled = report["projection"]
        assert ("Latch" in dict(direct["blocked_by"])) == (mode != "behind")
        assert direct["visible"] + sum(n for _, n in direct["blocked_by"]) == direct["projected"]
        assert bpy.context.object == glyph and bpy.context.scene.camera is None
        if not index:
            prior=folder/"before.json"
            prior.write_text(json.dumps(report),encoding="utf8")
            baseline=inspect_blender.load_baseline(prior,"Mark","auto")
        else:
            result=inspect_blender.compare_detail(baseline,report)
            assert f"{direct['visible']}/{direct['projected']}" in result
            print(result)
        print(mode, direct, report["crossing_candidates"])

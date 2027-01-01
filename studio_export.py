"""Run only in background Blender on a saved copy. Output directory must be new."""
import hashlib
import json
from pathlib import Path
import struct
import sys


def inspect_glb(path):
    with path.open("rb") as f:
        header, version, size, length, kind = struct.unpack("<4sIIII", f.read(20))
        if (header, version, size, kind) != (b"glTF", 2, path.stat().st_size, 0x4e4f534a) or length > 16_000_000:
            raise ValueError("Invalid GLB")
        data = json.loads(f.read(length))
    materials = data.get("materials", [])
    def binding(index):
        mat = materials[index]
        pbr = mat.get("pbrMetallicRoughness", {})
        tex = pbr.get("baseColorTexture")
        image = None
        if tex is not None:
            source = data["textures"][tex["index"]]["source"]
            image = data["images"][source].get("name", "")
        return dict(name=mat.get("name"), rgb=pbr.get("baseColorFactor", [1]*4)[:3], image=image)
    result = {}
    for node in data.get("nodes", []):
        if "mesh" not in node:
            continue
        name = node.get("name")
        if not name or name in result:
            raise ValueError("Need unique named mesh nodes")
        primitives = data["meshes"][node["mesh"]]["primitives"]
        result[name] = {p["material"]:binding(p["material"]) for p in primitives if "material" in p}
    return result


def differences(expected, actual):
    errors = []
    for obj, slots in expected.items():
        observed = list(actual.get(obj, {}).values())
        if sorted(slots) != sorted(m["name"] or "" for m in observed) or obj not in actual:
            errors.append(("assignment", obj))
            continue
        for m in observed:
            rgb, image = slots[m["name"]]
            if image != m["image"]:
                errors.append(("texture", m["name"]))
            if rgb is not None and not all(abs(a-b) <= 1e-5 for a,b in zip(rgb,m["rgb"],strict=True)):
                errors.append(("color", m["name"]))
    return sorted(set(errors))


def export(directory, viewport):
    import bpy
    if not bpy.app.background or not bpy.data.filepath:
        raise ValueError("Open a saved working copy in background Blender")
    directory.mkdir(exist_ok=False)
    expected, repair = {}, {}
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
            continue
        slots = expected[obj.name] = {}
        for i in {p.material_index for p in obj.data.polygons}:
            if not obj.material_slots:
                continue
            mat = obj.material_slots[i].material
            if not mat:
                continue
            nodes = mat.node_tree.nodes if mat.node_tree else []
            shaders = [n for n in nodes if n.type == "BSDF_PRINCIPLED"]
            if len(shaders) != 1:
                raise ValueError("Inspect custom shader: "+mat.name)
            color = shaders[0].inputs["Base Color"]
            image = None
            rgb = tuple(color.default_value[:3])
            if color.is_linked:
                source = color.links[0].from_node
                if source.type != "TEX_IMAGE" or not source.image:
                    raise ValueError("Inspect indirect texture: "+mat.name)
                image, rgb = Path(source.image.name).stem, None
            elif viewport and not mat.library:
                rgb = tuple(mat.diffuse_color[:3])
                repair[mat.name] = (color, rgb)
            slots[mat.name] = (rgb, image)
    if not expected:
        raise ValueError("No mesh objects")
    attempts = []
    for attempt in range(2):
        candidate = directory / f"candidate-{attempt}.glb"
        if "FINISHED" not in bpy.ops.export_scene.gltf(filepath=str(candidate), export_format="GLB", export_apply=True):
            raise ValueError("Export cancelled")
        actual = inspect_glb(candidate)
        errors = differences(expected, actual)
        attempts.append(dict(errors=errors[:20], count=len(errors)))
        if not errors:
            source = directory / "checked.blend"
            bpy.ops.wm.save_as_mainfile(filepath=str(source), copy=True)
            return dict(ok=True, attempts=attempts, meshes=len(expected),
                        materials=len({n for slots in expected.values() for n in slots}),
                        asset=candidate.name, sha256=hashlib.sha256(candidate.read_bytes()).hexdigest(),
                        src=hashlib.sha256(source.read_bytes()).hexdigest())
        if attempt or not all(kind=="color" and name in repair for kind,name in errors):
            break
        for _, name in errors:
            socket, rgb = repair[name]
            socket.default_value = (*rgb, socket.default_value[3])
    return dict(ok=False, attempts=attempts, reason="Unresolved export mismatch. Keep previous asset.")


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--")+1:]
    folder = Path(args[0]).resolve()
    report = export(folder, args[1:] == ["--viewport-colors"])
    (folder/"report.json").write_text(json.dumps(report), encoding="utf8")
    print(json.dumps(report))
    if not report["ok"]:
        raise ValueError(report["reason"])

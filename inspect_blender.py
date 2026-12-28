"""Scripts sent only on explicit CLI requests. Paths belong to the PC."""
CHECKPOINT = """
import bpy, pathlib
target = pathlib.Path(OUTPUT) / "exports" / (LABEL+".blend")
if target.exists():
    raise RuntimeError("Checkpoint exists")
if 'FINISHED' not in bpy.ops.wm.save_as_mainfile(filepath=str(target),copy=True,relative_remap=True):
    raise RuntimeError("Save failed")
print(target, target.stat().st_size)
"""

VIEWS = """
import bpy, pathlib
from mathutils import Vector
from itertools import product

def inspect_views():
    paths = [pathlib.Path(OUTPUT) / "renders" / (LABEL+"_"+suffix+".png")
             for suffix in ("front","side","back","threequarter") + (("top",) if globals().get("TOP") else ())]
    if any(p.exists() for p in paths):
        raise RuntimeError("Output exists")
    sources = [o for o in bpy.context.selected_objects if o.type=="MESH" and o.visible_get()]
    if not sources:
        raise RuntimeError("Select visible mesh objects")
    graph = bpy.context.evaluated_depsgraph_get()
    scene = bpy.data.scenes.new("Bridge inspection")
    objects, meshes = [], []
    camera = None
    try:
        bounds = []
        for obj in sources:
            evaluated = obj.evaluated_get(graph)
            mesh = bpy.data.meshes.new_from_object(evaluated, depsgraph=graph)
            meshes.append(mesh)
            clone = bpy.data.objects.new("Inspection", mesh)
            objects.append(clone)
            scene.collection.objects.link(clone)
            clone.matrix_world = evaluated.matrix_world.copy()
            bounds.extend(evaluated.matrix_world @ Vector(v) for v in evaluated.bound_box)
        low, high = [Vector([fn(v[i] for v in bounds) for i in range(3)]) for fn in (min,max)]
        center = (low+high)*.5
        span = max((high-low).length, .001)
        camera = bpy.data.cameras.new("Inspection")
        cam = bpy.data.objects.new("Inspection",camera)
        objects.append(cam)
        scene.collection.objects.link(cam)
        scene.camera = cam
        camera.type = 'ORTHO'
        camera.ortho_scale = span*1.08
        camera.clip_start = span*.001
        camera.clip_end = span*10
        scene.render.engine = 'BLENDER_WORKBENCH'
        scene.render.resolution_x = scene.render.resolution_y = 640
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = 'PNG'
        scene.display.shading.light = 'STUDIO'
        scene.display.shading.color_type = 'MATERIAL'
        scene.display.shading.show_cavity = True
        for direction,path in zip(((0,-1,0),(1,0,0),(0,1,0),(1,-1,.65),(0,0,1)),paths):
            cam.location = center + Vector(direction).normalized()*span*3
            cam.rotation_euler = (center-cam.location).to_track_quat('-Z','Y').to_euler()
            if direction==(0,0,1):
                cam.rotation_euler=(0,0,0)
            scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True,scene=scene.name)
            print(path, path.stat().st_size)
    finally:
        bpy.data.scenes.remove(scene)
        for obj in objects:
            bpy.data.objects.remove(obj,do_unlink=True)
        for mesh in meshes:
            bpy.data.meshes.remove(mesh)
        if camera:
            bpy.data.cameras.remove(camera)

inspect_views()
"""

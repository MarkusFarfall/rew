"""Isolated articulated assembly and Draco delivery fixture for Edge."""
import bpy, sys
from pathlib import Path
out=Path(sys.argv[-1])
out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
def part(name,position,size,color):
    bpy.ops.mesh.primitive_cube_add(size=1,location=position)
    obj=bpy.context.object
    obj.name=name
    obj.scale=size
    m=bpy.data.materials.new(name+"Paint")
    m.use_nodes=True
    m.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value=(*color,1)
    obj.data.materials.append(m)
    bevel=obj.modifiers.new("Rim","BEVEL")
    bevel.width=.04
    bevel.segments=4
    return obj
part("Base",(0,0,0),(2,1,.6),(.18,.34,.89))
lid=part("Lid",(0,0,.5),(2,1,.3),(.2,.85,.55))
for frame,z in [(0,.5),(24,1.2),(48,.5)]:
    lid.location.z=z
    lid.keyframe_insert(data_path="location",frame=frame)
bpy.context.scene.frame_start=0
bpy.context.scene.frame_end=48
bpy.context.scene.frame_set(0)
bpy.ops.wm.save_as_mainfile(filepath=str(out/"assembly.blend"))
for compressed in (False,True):
    bpy.ops.export_scene.gltf(filepath=str(out/("draco.glb" if compressed else "base.glb")),
        export_format="GLB",export_apply=True,export_draco_mesh_compression_enable=compressed)

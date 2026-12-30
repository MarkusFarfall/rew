"""Opt in by passing Blender's executable as argv[1]. A separate factory scene only."""
import bpy, sys
from pathlib import Path

out=Path(sys.argv[-1])
bpy.ops.wm.read_factory_settings(use_empty=True)
for i,name in enumerate(("Body","Door")):
    bpy.ops.mesh.primitive_cube_add(size=1,location=(i*1.1,0,0))
    ob=bpy.context.object
    ob.name=name
    m=bpy.data.materials.new(name+"Paint")
    m.diffuse_color=(1,0.2+i*0.5,0.1,1)
    ob.data.materials.append(m)
bpy.ops.export_scene.gltf(filepath=str(out),export_format="GLB")

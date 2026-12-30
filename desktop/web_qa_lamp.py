"""Factory scene for the browser critic test. blender -b --factory-startup ... -- file.glb"""
import sys, math, bpy
from mathutils import Vector

bpy.ops.wm.read_factory_settings(use_empty=True)
def cylinder(name,r1,r2,a,b,color):
    axis=Vector(b)-Vector(a)
    bpy.ops.mesh.primitive_cone_add(vertices=64,radius1=r1,radius2=r2,depth=axis.length,location=(Vector(a)+Vector(b))/2)
    part=bpy.context.object
    part.name=name
    part.rotation_euler=axis.to_track_quat("Z","Y").to_euler()
    material=bpy.data.materials.new(name)
    material.diffuse_color=(*color,1)
    material.use_nodes=True
    material.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value=(*color,1)
    part.data.materials.append(material)
    edge=part.modifiers.new("Edge","BEVEL")
    edge.width=min(.012,r1/4,r2/4)
    edge.segments=3
steel=(.42,.53,.62)
cylinder("Base",.48,.43,(0,0,0),(0,0,.13),steel)
cylinder("Arm",.044,.044,(0,0,.12),(0,0,1.78),steel)
cylinder("Joint",.08,.08,(0,-.07,1.78),(0,.07,1.78),steel)
cylinder("Support",.04,.04,(0,0,1.78),(.56,0,2.16),steel)
cylinder("Shade",.45,.20,(.56,0,1.62),(.56,0,2.21),(1,.19,.02))
bpy.ops.export_scene.gltf(filepath=sys.argv[-1],export_format="GLB",export_apply=True)

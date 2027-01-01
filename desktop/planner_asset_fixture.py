"""Opt-in mechanical fixture for test_environment.py air <blender.exe>."""
from pathlib import Path
import shutil
import subprocess

# Run only in a dedicated background instance, never in the user's scene.
EXPORT = """
import bpy, sys
from mathutils import Vector
from pathlib import Path
out=Path(sys.argv[-1])
bpy.ops.wm.read_factory_settings(use_empty=True)
for name,pos,dims in (("Body",(0,0,0),(.84,.2,.26)),("Flap",(0,-.109,-.06),(.72,.008,.052)),("Panel",(0,-.105,.044),(.81,.007,.13))):
    bpy.ops.mesh.primitive_cube_add(size=1,location=pos)
    obj=bpy.context.object
    obj.name=name
    obj.dimensions=dims
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    if name=="Flap":
        for v in obj.data.vertices:v.co.z-=.026
    mat=bpy.data.materials.new(name)
    mat.diffuse_color=(.3,.55,.75,1) if name=="Flap" else (.8,.8,.8,1)
    obj.data.materials.append(mat)
bpy.ops.wm.save_as_mainfile(filepath=str(out.with_suffix(".blend")))
bpy.ops.export_scene.gltf(filepath=str(out),export_format="GLB")
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(out))
flap=bpy.data.objects["Flap"]
assert (flap.dimensions-Vector((.72,.008,.052))).length<1e-5
assert (flap.location-Vector((0,-.109,-.06))).length<1e-5
assert abs(max(v.co.z for v in flap.data.vertices))<1e-5
"""
PAGE = """
import * as T from 'three'
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js'
import {observeScene} from './studio-scene.mjs'
const root=document.querySelector('#root')
root.innerHTML='<button disabled id="toggle">Open</button><button disabled id="reverse">Reverse</button><button id="missing">Test missing file</button><output id="status">Silent</output>'
const renderer=new T.WebGLRenderer(), scene=new T.Scene()
const camera=new T.PerspectiveCamera(40,1,.01,10)
renderer.setSize(340,340)
renderer.domElement.id='device'
root.append(renderer.domElement)
camera.position.z=1.6
scene.add(new T.AmbientLight(0xffffff,2))
observeScene(renderer,scene)
new GLTFLoader().load('/device.glb',({scene:model})=>{
 scene.add(model)
 const flap=model.getObjectByName('Flap'),panel=model.getObjectByName('Panel')
 const start=panel.position.clone(),hinge=flap.position.clone()
 const draw=()=>renderer.render(scene,camera)
 const toggle=document.querySelector('#toggle'),reverse=document.querySelector('#reverse')
 toggle.disabled=reverse.disabled=false
 toggle.onclick=()=>{
   flap.rotation.x=flap.rotation.x?0:-Math.PI/3
   draw()
   if(!flap.position.equals(hinge))throw Error('hinge drift')
   toggle.dataset.angle=String(Math.round(T.MathUtils.radToDeg(flap.rotation.x)))
 }
 reverse.onclick=()=>{
   for(let i=0;i<10;i++){
     for(const t of [0,.25,.5,.25,0,.5,1,.5,0]){
       panel.position.copy(start)
       panel.position.z+=t*.18
       panel.updateMatrixWorld(true)
       if(Math.abs(panel.position.z-start.z-t*.18)>1e-6)throw Error('incorrect displacement')
     }
     if(!panel.position.equals(start))throw Error('assembly drift')
   }
   draw()
   reverse.dataset.cycles='10'
 }
 draw()
})
const sound=new Audio()
sound.onerror=()=>document.querySelector('#status').textContent='Recording unavailable'
document.querySelector('#missing').onclick=()=>{sound.src='/missing.wav'}
"""

def prepare(ws, root, blender):
    script=ws/"export.py"
    script.write_text(EXPORT,encoding="utf8")
    path=root/"public/device.glb"
    path.parent.mkdir(exist_ok=True)
    subprocess.run([blender,"-b","--factory-startup","--disable-autoexec","--python-exit-code","1","-P",str(script),"--",str(ws/"device.glb")],
                   check=True,timeout=90,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    shutil.copyfile(ws/"device.glb",path)
    shutil.copyfile(Path(__file__).with_name("studio-scene.mjs"),root/"studio-scene.mjs")
    (root/"main.js").write_text(PAGE,encoding="utf8")
    return [
        dict(op="scene",selector="#device",object="Flap",framed=True,meshes=True),
        dict(op="click",selector="#toggle"),dict(op="state",selector="#toggle",attr="data-angle",value="-60"),
        dict(op="click",selector="#reverse"),dict(op="state",selector="#reverse",attr="data-cycles",value="10"),
        dict(op="click",selector="#toggle"),dict(op="state",selector="#toggle",attr="data-angle",value="0"),
        dict(op="scene",selector="#device",targets=["Flap"],sameTransforms=0),
        dict(op="text",selector="#status",value="Silent"),
    ]

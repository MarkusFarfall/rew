import * as THREE from "three"
import {OrbitControls} from "three/addons/controls/OrbitControls.js"
import {GLTFLoader} from "three/addons/loaders/GLTFLoader.js"
import {DRACOLoader} from "three/addons/loaders/DRACOLoader.js"
import {KTX2Loader} from "three/addons/loaders/KTX2Loader.js"
import {MeshoptDecoder} from "three/addons/libs/meshopt_decoder.module.js"
import {observeScene} from "./studio-scene.mjs"

const canvas=document.querySelector("#viewer")
const renderer=new THREE.WebGLRenderer({canvas,antialias:true,alpha:true})
const scene=new THREE.Scene()
const camera=new THREE.PerspectiveCamera(38,1,.01,1000)
const controls=new OrbitControls(camera,canvas)
const status=document.querySelector("#status")
const title=document.querySelector("#title")
observeScene(renderer,scene)
const light=new THREE.DirectionalLight(0xffedde,3)
light.position.set(4,7,3)
scene.add(light,new THREE.HemisphereLight(0xd6efff,0x62768b,2))
const draw=()=>renderer.render(scene,camera)
const resize=()=>{
  if(!canvas.clientWidth||!canvas.clientHeight)return
  camera.aspect=canvas.clientWidth/canvas.clientHeight
  // Preserve the narrow-axis framing on phones, including after rotation.
  camera.fov=THREE.MathUtils.radToDeg(2*Math.atan(Math.tan(THREE.MathUtils.degToRad(19))/Math.min(1,camera.aspect/.85)))
  camera.updateProjectionMatrix()
  renderer.setPixelRatio(Math.min(devicePixelRatio,2))
  renderer.setSize(canvas.clientWidth,canvas.clientHeight,false)
  draw()
}
controls.addEventListener("change",draw)
window.addEventListener("resize",resize)
document.querySelector("#reset").onclick=()=>{controls.reset();draw()}
async function main(){
  const {asset}=await (await fetch("./model.json")).json()
  const loader=new GLTFLoader()
  const draco=new DRACOLoader().setDecoderPath("./lib/addons/libs/draco/gltf/")
  const ktx=new KTX2Loader().setTranscoderPath("./lib/addons/libs/basis/").detectSupport(renderer)
  loader.setDRACOLoader(draco).setKTX2Loader(ktx).setMeshoptDecoder(MeshoptDecoder)
  const gltf=asset?await loader.loadAsync(asset).finally(()=>{draco.dispose();ktx.dispose()}):null
  const object=asset?gltf.scene:
    new THREE.Mesh(new THREE.TorusKnotGeometry(.8,.24,184,24),new THREE.MeshStandardMaterial({color:0x54cabc,roughness:.28,metalness:.36}))
  if(!asset)object.name="Sample"
  scene.add(object)
  if(gltf?.animations.length)installPlayer(object,gltf.animations)
  const {center,radius}=new THREE.Box3().setFromObject(object).getBoundingSphere(new THREE.Sphere())
  if(!(radius>0))throw Error("Пустая модель")
  camera.position.set(1,.45,1.8).normalize().multiplyScalar(radius*4.6).add(center)
  camera.near=radius/1000;camera.far=radius*100
  controls.target.copy(center)
  controls.update();controls.saveState()
  title.textContent=asset?"Просмотр модели":"Тестовая сцена"
  status.textContent=asset?"Потяните, чтобы повернуть модель":"Подключите GLB в model.json"
  resize()
  canvas.dataset.ready="true"
}
function installPlayer(model,clips){
  const mixer=new THREE.AnimationMixer(model)
  const controls=document.querySelector("#motion")
  const choose=controls.querySelector("select"),toggle=controls.querySelector("button"),seek=controls.querySelector("input")
  clips.forEach((clip,index)=>choose.add(new Option(clip.name||"Движение "+(index+1),String(index))))
  let action,frame,previous
  function position(value){
    seek.value=String(value)
    action.time=action.getClip().duration*value/1000
    mixer.update(0)
    draw()
  }
  function pause(){
    cancelAnimationFrame(frame)
    frame=0
    toggle.textContent="Пуск"
  }
  function tick(t){
    const v=Number(seek.value)+(t-previous)/action.getClip().duration
    previous=t
    position(Math.min(1000,v))
    if(v<1000)frame=requestAnimationFrame(tick)
    else pause()
  }
  choose.onchange=()=>{
    pause()
    mixer.stopAllAction()
    action=mixer.clipAction(clips[Number(choose.value)])
    action.clampWhenFinished=true
    action.setLoop(THREE.LoopOnce,1).play()
    action.paused=true
    position(0)
  }
  seek.oninput=()=>{pause();position(Number(seek.value))}
  toggle.onclick=()=>{
    if(frame)return pause()
    if(Number(seek.value)===1000)position(0)
    toggle.textContent="Пауза"
    previous=performance.now()
    frame=requestAnimationFrame(tick)
  }
  controls.hidden=false
  choose.onchange()
}
main().catch(error=>{title.textContent="Ошибка загрузки";status.textContent=error.message;console.error(error)})

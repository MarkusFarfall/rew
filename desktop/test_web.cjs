// Real Edge, temporary files, no project or user profile.
const fs=require("node:fs"),path=require("node:path"),http=require("node:http"),assert=require("node:assert/strict")
const probe=require("./web_probe.cjs")
const root=fs.mkdtempSync(path.join(__dirname,"web-test-"))
let seq=0
async function check(url,steps=[],options={}){
 const r=await probe({url,steps,interactive:true,output:path.join(root,++seq+".png"),...options})
 console.log(seq,r.elapsedMs,r.issues,r.steps.map(s=>s.scene?.frame))
 return r
}
async function forms(){
 const server=http.createServer((req,res)=>{
  if(req.url==="/save"){res.writeHead(422);res.end();return}
  if(req.url==="/draco.wasm"){res.writeHead(404);res.end();return}
  const mode=req.url.slice(1)
  res.setHeader("Content-Type","text/html")
  if(mode==="dialog")return res.end('<button id="start" onclick="modal.showModal()">Open</button><dialog id="modal"><button autofocus id="close">Close</button></dialog>')
  if(mode==="assets")return res.end('<script>fetch("/draco.wasm");fetch("/broken.glb")</script><canvas style="height:0"></canvas>')
  if(mode==="two")return res.end('<canvas id="a"></canvas><canvas id="b"></canvas><button id="swap" onclick="a.replaceWith(a.cloneNode())">swap</button><button id="lose" onclick="b.getContext(\'webgl2\').getExtension(\'WEBGL_lose_context\').loseContext()">lose</button><script>a.__studioRead=()=>({frame:2});b.__studioRead=()=>({frame:5})</script>')
  res.setHeader("Content-Type","text/html")
  res.end(`<style>@media(min-width:411px) and (max-width:429px){#wide{width:700px}}</style><div id=wide>content</div><button id=save>Save</button><p id=result></p>
  ${mode==="cover"?"<div style='position:fixed;inset:0'></div>":""}
  <script>result.textContent=localStorage.saved||'pending';save.onclick=()=>{${({fail:"fetch('/save',{method:'POST'})",bad:"throw Error('bad')",fake:"result.textContent='saved'",good:"result.textContent=localStorage.saved='saved'"})[mode]||""}}</script>`)
 })
 await new Promise(ok=>server.listen(0,"127.0.0.1",ok))
 try{
  const url="http://127.0.0.1:"+server.address().port
  for(const [mode,reason] of Object.entries({cover:"covered",fail:"http",bad:"exception",fake:"step",good:null})){
   const steps=[{op:"click",selector:"#save"},{op:"text",selector:"#result",value:"saved"},{op:"reload"},{op:"text",selector:"#result",value:"saved"}]
   const r=await check(url,steps,{path:"/"+mode})
   assert.equal(r.issues[0]?.kind||null,reason)
  }
  assert.deepEqual((await check(url,[],{width:420})).layout.overflow,["div#wide"])
  assert.deepEqual((await check(url,[],{width:430})).layout.overflow,[])
  const click=selector=>({op:"click",selector}),focus=selector=>({op:"focus",selector}),read=selector=>({op:"scene",selector})
  assert((await check(url,[click("#start"),focus("#close"),{op:"key",value:"Escape"},{op:"hidden",selector:"#modal"},focus("#start")],{path:"/dialog"})).ok)
  const bad=await check(url,[],{path:"/assets"})
  assert(bad.stale&&["decoder","mime","empty canvas"].every(k=>bad.issues.some(i=>i.kind===k)))
  const pair=await check(url,[read("#a"),read("#b"),click("#swap"),{...read("#a"),after:0}],{path:"/two"})
  assert(pair.stale&&pair.steps[1].scene.frame===5&&pair.issues.some(i=>i.detail.includes("canvas replaced")))
  const lost=await check(url,[click("#lose"),{op:"hold",value:"ArrowRight",ms:150}],{path:"/two"})
  assert(lost.stale&&lost.issues.some(i=>i.kind==="context"))
 }finally{server.close()}
}
async function scenes(){
 const {build}=await import("vite")
 if(process.env.STUDIO_TEST_GLB)fs.copyFileSync(process.env.STUDIO_TEST_GLB,path.join(root,"demo.glb"))
 fs.copyFileSync(path.join(__dirname,"studio-scene.mjs"),path.join(root,"scene.js"))
 fs.writeFileSync(path.join(root,"index.html"),'<body style="margin:0"><div id="root" style="height:400px"></div><script type=module src="/app.jsx"></script></body>')
 fs.writeFileSync(path.join(root,"app.jsx"),`
 import * as THREE from "three"
 import {GLTFLoader} from "three/addons/loaders/GLTFLoader.js"
 import React from "react"
 import {createRoot} from "react-dom/client"
 import {Canvas,useThree} from "@react-three/fiber"
 import {observeScene} from "./scene.js"
 const host=document.querySelector("#root")
 function Hook(){
  const {gl,scene,invalidate}=useThree()
  React.useEffect(()=>{const off=observeScene(gl,scene);invalidate();return off},[gl,scene,invalidate])
  return null
 }
 function App(){
  const [x,move]=React.useState(0)
  return <><button onClick={()=>move(1)}>move</button><Canvas frameloop="demand"><Hook/><mesh name="unit" position-x={x}><boxGeometry/><meshBasicMaterial color="orange"/></mesh></Canvas></>
 }
 if(location.pathname==="/react")createRoot(host).render(<button>ready</button>)
 else if(location.pathname==="/game"){
  const gl=new THREE.WebGLRenderer(),scene=new THREE.Scene(),camera=new THREE.PerspectiveCamera(50,2,0.1,100)
  gl.setSize(480,240);camera.position.z=5
  host.append(gl.domElement);observeScene(gl,scene)
  new GLTFLoader().load("/demo.glb",({scene:model})=>{
   scene.add(model)
   const door=model.getObjectByName("Door"),base=door.position.x
   if(Math.abs(base-1.1)>0.001||door.material===model.getObjectByName("Body").material)throw Error("bad export")
   const player=new THREE.Mesh(new THREE.BoxGeometry(.3,.4,.3),new THREE.MeshNormalMaterial())
   player.name="Player";scene.add(player)
   const trigger=new THREE.Box3(new THREE.Vector3(.7,-1,-1),new THREE.Vector3(1.3,1,1))
   const wall=new THREE.Box3(new THREE.Vector3(1.55,-1,-1),new THREE.Vector3(1.8,1,1))
   let zone=0,items=0
   const draw=()=>{door.position.x=base+zone;host.dataset.state=zone+"-"+items;gl.render(scene,camera)}
   addEventListener("keydown",e=>{
    const old=player.position.x
    if(e.key==="ArrowRight")player.position.x++
    if(e.key==="ArrowLeft")player.position.x--
    if(e.key==="r")player.position.x=items=0
    if(player.position.x<0||player.position.x>2||(!items&&wall.intersectsBox(new THREE.Box3().setFromObject(player).expandByPoint(new THREE.Vector3(old,0,0)))))player.position.x=old
    zone=player.position.x
    if(e.key==="e"&&trigger.intersectsBox(new THREE.Box3().setFromObject(player)))items=1
    draw()
   })
   draw()
  })
 }
 else if(location.pathname==="/fiber")createRoot(host).render(<App/>)
 else{
  const gl=new THREE.WebGLRenderer(),scene=new THREE.Scene(),camera=new THREE.PerspectiveCamera(50,2,0.1,100)
  gl.setSize(480,240);camera.position.z=5
  const mesh=new THREE.Mesh(new THREE.BoxGeometry(),new THREE.MeshBasicMaterial({color:"orange"}))
  mesh.name="unit";scene.add(mesh);observeScene(gl,scene)
  const b=document.createElement("button");b.textContent="move";host.append(b,gl.domElement)
  b.onclick=()=>{mesh.position.x=1;gl.render(scene,camera)}
  gl.render(scene,camera)
 }`)
 await build({root,logLevel:"error"})
 const server=http.createServer((req,res)=>{
  if(req.url==="/demo.glb"){res.setHeader("Content-Type","model/gltf-binary");res.end(fs.readFileSync(path.join(root,"demo.glb")));return}
  const file=path.join(root,"dist",req.url.startsWith("/assets/")?path.basename("assets")+"/"+path.basename(req.url):"index.html")
  res.setHeader("Content-Type",file.endsWith(".js")?"application/javascript":"text/html");res.end(fs.readFileSync(file))
 })
 await new Promise(ok=>server.listen(0,"127.0.0.1",ok))
 try{
  const url="http://127.0.0.1:"+server.address().port
  assert.equal((await check(url,[{op:"visible",selector:"button"}],{path:"/react"})).ok,true)
  if(process.env.STUDIO_TEST_GLB){
   const state=value=>({op:"state",selector:"#root",attr:"data-state",value}),key=value=>({op:"key",value}),read={op:"scene",selector:"canvas"}
   const r=await check(url,[state("0-0"),read,key("e"),state("0-0"),key("ArrowRight"),key("ArrowRight"),state("1-0"),key("e"),key("e"),state("1-1"),read,key("ArrowRight"),state("2-1"),key("ArrowLeft"),key("ArrowLeft"),state("0-1"),key("r"),state("0-0"),read,key("ArrowRight"),key("e"),state("1-1"),{op:"reload"},state("0-0")],{path:"/game"})
   assert(r.ok)
   const positions=r.steps.filter(x=>x.scene).map(x=>x.scene.objects.find(o=>o.name==="Door").matrix[12])
   // GLB stores the initial translation in float32. The observer now keeps full precision.
   const start=Math.fround(1.1)
   assert.deepEqual(positions,[start,start+1,start])
  }
  for(const route of ["/plain","/fiber"]){
   const read={op:"scene",selector:"canvas"}
   const r=await check(url,[read,{op:"click",selector:"button"},{...read,after:0}],{path:route,selector:"canvas"})
   assert.equal(r.ok,true)
   assert.equal(r.steps[0].scene.objects[0].matrix[12],0)
   assert.equal(r.steps[2].scene.objects[0].matrix[12],1)
   assert(r.steps[2].scene.frame>r.steps[0].scene.frame)
  }
 }finally{server.close()}
}
;(async()=>{try{await forms();await scenes()}finally{fs.rmSync(root,{recursive:true,force:true})}})().catch(e=>{console.error(e);process.exitCode=1})

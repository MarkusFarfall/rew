const assert=require("node:assert/strict")
const {buildSync}=require("esbuild")
const result=buildSync({stdin:{contents:'export * from "./src/library";export * from "./src/tasks";export * from "./src/nyx";export * from "./src/webMethods"',resolveDir:process.cwd()},bundle:true,platform:"node",write:false})
const mod={}
new Function("module",result.outputFiles[0].text)(mod)
const {availableFor,selectGuides,initial,specification,studioTask,requestFor,selectMaterials,detailRequest,brief,recommend}=mod.exports
const web=availableFor("web")
assert.equal(web.length,23)
assert.equal(new Set(web.map(g=>g.id)).size,23)
assert(availableFor("auto").every(g=>g.engine!=="web"))
assert(availableFor("both").every(g=>g.engine!=="web"))
assert(availableFor("web-blender").some(g=>g.engine==="blender"))
const target={environment:true,build:true,edit:true,input:true,blender:false,stack:[]}
for(const guide of web){
  assert.match(guide.source,/github\.com\/.*\/(tree|blob)\/[a-f0-9]{40}\//)
  assert.match(guide.reference,/2026/)
  assert(selectGuides(guide.example,"web").some(g=>g.id===guide.id),guide.id)
  const s=specification(guide.example,{...initial,webProject:target},undefined,[],[])
  s.guides=[guide.id]
  s.hints.skills=recommend(target,s.task)
  const spec=studioTask(s)
  const first=JSON.parse(requestFor(spec,"fixture").messages[0].content)
  assert.deepEqual(first.library.map(v=>v[0]),[guide.id])
  const selected=selectMaterials(JSON.stringify({editor:"unity",mode:"create",ids:["car"],skills:["unity-ui","web-interface"]}),spec)
  assert.deepEqual(selected.ids,[guide.id])
  assert(!selected.skills.includes("unity-ui"))
  const second=JSON.parse(detailRequest(spec,"fixture","",selected).messages[0].content)
  assert.equal(second.library[0][3],guide.work)
  const text=brief(spec,"web-case","{{BRIDGE_CONNECT}}",false,false,"",true)
  assert(text.includes(guide.check)&&text.includes("web deps")&&text.includes("web server"))
}
console.log("23 guided projects, both planner stages and editor isolation OK")

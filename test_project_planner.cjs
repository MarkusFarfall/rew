const {buildSync}=require("esbuild")
const result=buildSync({stdin:{contents:'export * from "./src/library";export * from "./src/tasks";export * from "./src/nyx";export * from "./src/webMethods"',resolveDir:process.cwd()},bundle:true,platform:"node",write:false})
const mod={}
new Function("module",result.outputFiles[0].text)(mod)
const {availableFor,selectGuides,initial,specification,studioTask,requestFor,selectMaterials,detailRequest,brief,recommend,library}=mod.exports
const task="мне надо веб проект лютый красивый с анимациями и т.д. , так же надо сделать уникальный дизайн, интегрировать три джс, и использовать блендер для создания реалитсичных моделей.  так же сделай модель в блендере очень реалистичную кондиционера, и сделай ему анимации и взрыв схему, и реальные звуки. так же интегрируй в три джс это все чтобы отлично работало и добавь персонажа анимировано тудаже."

const assert=require("node:assert/strict")
const {analyze}=mod.exports
const target={environment:true,commands:true,build:true,edit:true,input:true,blender:true,stack:[]}
function make(text=task,webProject=target){
 return studioTask(specification(text,{...initial,engine:webProject.blender?"blender":"auto",webProject}))
}
const spec=make()
assert(spec.guides.includes("project-air"),"missing air conditioner project")
assert(spec.guides.includes("explode"))
assert.equal(spec.outcomes.length,8)
assert.equal(make(task,{...target,blender:false}).outcomes.filter(o=>o.blocked).length,1)
assert(!make("Встрой готовый GLB без Blender, без звуков и персонажей",{...target,blender:false}).outcomes.some(o=>o.blocked||["sound","character"].includes(o.id)))
for(const alias of ["три джс","три джи эс","триджс","three.js"]){
 const s=make(alias,{...target,blender:false})
 assert(s.hints.skills.includes("web-three"))
 assert(!s.guides.includes("web-three-material"))
}
assert(!make("Поправь только цвет кнопки кондиционера").guides.some(id=>id.startsWith("project-")))
assert(!make("Загрузи готовую модель из Blender в Three.js",{...target,blender:false}).outcomes.some(o=>o.blocked))
assert.equal(make("Исправь только цвет кнопки").outcomes.length,0)
assert(!selectMaterials(JSON.stringify({ids:["project-air"],skills:["web-interface"]}),make("Поправь только цвет кнопки")).ids.includes("project-air"))
const web=availableFor("web")
assert.equal(web.filter(g=>g.id.startsWith("project-")).length,6)
for(const g of web.filter(g=>g.id.startsWith("project-")))assert(make(g.example).outcomes.length>0,g.id)
for(const g of web)assert(selectGuides(g.example,"web").some(x=>x.id===g.id),g.id)
const aiPick={editor:"blender",mode:"create",ids:["web-fiber-config"],skills:["web-interface"]}
const selected=selectMaterials(JSON.stringify(aiPick),spec)
assert(selected.ids.includes("explode")&&selected.ids.includes("project-air"))
assert.equal(JSON.parse(detailRequest(spec,"fixture","",selected).messages[0].content).outcomes.length,8)
const manual={...spec,manualGuides:true,guides:["web-fiber-config"]}
assert.deepEqual(selectMaterials(JSON.stringify(aiPick),manual).ids,manual.guides)
const filtered={...spec,pinned:["web-fiber-config"],excluded:["explode"]}
const pick=selectMaterials(JSON.stringify({...aiPick,ids:["explode"]}),filtered)
assert(pick.ids.includes("web-fiber-config")&&!pick.ids.includes("explode"))
async function test(){
 let pass,calls=0
 const incomplete={title:"Кресло",plan:{goal:"Каталог",checks:"Цвет"},production:{text:"Build an interactive configurator to show a responsive catalog layout. Show the user an updated color and product price.",checks:"Check the swatch updates the listed amount."}}
 const fake=async()=>{calls++;if(calls===2)throw Error("offline")
 return {content:[{type:"text",text:JSON.stringify(calls===1?aiPick:incomplete)}]}}
 const args=[spec,"claude-haiku-5-5","",new AbortController().signal,"",fake]
 await assert.rejects(analyze(...args,x=>pass=x),/offline/)
 assert(pass)
 const result=await analyze(...args,undefined,pass)
 assert.equal(calls,3)
 assert(result.notes.some(n=>n.includes("локальн")))
 const output=brief({...spec,hints:result.hints},"test","",false,false,"",true)
 assert(!output.includes("product price"))
 for(const row of spec.outcomes)assert(output.includes(row.check),row.id)
 const partial={...incomplete,production:{...incomplete.production,text:task},coverage:[
   {id:"design",action:"Design a hero layout based on the shape of the front panel.",check:"Inspect mobile layout at 390px and 1440px."},
   {id:"character",action:"x",check:"ok"}]}
 partial.coverage=partial.coverage.map(row=>[row.id,row.action,row.check].join(" | ")).join("\n")
 assert(detailRequest(spec,"fixture","",selected).system.includes('"coverage":""'))
 const repaired=await analyze(...args.slice(0,5),async()=>({content:[{type:"text",text:JSON.stringify(partial)}]}),undefined,pass)
 assert(repaired.hints.production.text.includes("shape of the front panel"))
 assert(repaired.hints.production.checks.includes("foot contact"))
 const shared="Verify the complete workflow after a cold reload."
 const mobile="Inspect the mobile layout at 390px and desktop at 1440px, including keyboard focus."
 const replay={...partial,production:{text:task,checks:[shared,"design: "+mobile,"[design] "+mobile,"character: ok"].join("\n")}}
 const merged=await analyze(...args.slice(0,5),async()=>({content:[{type:"text",text:JSON.stringify(replay)}]}),undefined,pass)
 const lines=merged.hints.production.checks.split("\n")
 assert.equal(lines.length,1+spec.outcomes.length)
 assert.equal(lines[0],shared)
 assert(lines.find(x=>x.startsWith("[design] ")).includes(mobile))
 assert.equal(lines.join("").split(mobile).length,2)
 assert(lines.join("").includes("Inspect mobile layout at 390px and 1440px."))
 const legacy={...replay,coverage:undefined,production:{text:task+" Design a hero layout based on the panel.",checks:[shared,"design: "+mobile,"design: 320px","sound: Missing audio must not freeze controls. Verify recording rights.","model: invoke Blender"].join("\n")}}
 const denied=make(task,{...target,blender:false})
 const again=await analyze(denied,...args.slice(1,5),async()=>({content:[{type:"text",text:JSON.stringify(legacy)}]}),undefined,{...pass,selected:selectMaterials(JSON.stringify(aiPick),denied)})
 const checks=again.hints.production.checks
 for(const value of [shared,mobile,"320px","Missing audio","recording rights","without invoking Blender"])assert(checks.includes(value),checks)
 assert(!checks.includes("invoke Blender"))
 assert(merged.hints.production.checks.includes("foot contact"))
 assert(detailRequest(spec,"fixture","",selected).system.includes("shared integration tests"))
 console.log("Web project selection, 8 outcomes, grants, exclusions, interrupted planner and recovery OK")
}
test().catch(e=>{console.error(e);process.exitCode=1})

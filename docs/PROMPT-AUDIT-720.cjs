// Run from the Studio repository root with node docs/PROMPT-AUDIT-720.cjs.
// Diagnostic for tag studio-v7.2.0. All planner responses below are local fixtures.
const {buildSync}=require("esbuild")
const result=buildSync({stdin:{contents:'export * from "./src/library";export * from "./src/tasks";export * from "./src/nyx";export * from "./src/webMethods"',resolveDir:process.cwd()},bundle:true,platform:"node",write:false})
const mod={}
new Function("module",result.outputFiles[0].text)(mod)
const {availableFor,selectGuides,initial,specification,studioTask,requestFor,selectMaterials,detailRequest,brief,recommend,library}=mod.exports
const task="мне надо веб проект лютый красивый с анимациями и т.д. , так же надо сделать уникальный дизайн, интегрировать три джс, и использовать блендер для создания реалитсичных моделей.  так же сделай модель в блендере очень реалистичную кондиционера, и сделай ему анимации и взрыв схему, и реальные звуки. так же интегрируй в три джс это все чтобы отлично работало и добавь персонажа анимировано тудаже."

const assert=require("node:assert/strict")
for(const scope of ["web","blender","unity","babylon"]){
 const pool=availableFor(scope)
 const examples=pool.filter(g=>g.example)
 const misses=examples.filter(g=>!selectGuides(g.example,scope).some(x=>x.id===g.id))
 console.log(scope,examples.length,misses.length,misses.map(g=>g.id))
}
for(const scope of ["web","web-blender"]){
 const pool=availableFor(scope)
 console.log("Local",scope,selectGuides(task,scope).map(g=>g.id),pool.length)
}
const target={environment:true,commands:true,build:true,edit:true,input:true,blender:true,stack:[]}
const s=specification(task,{...initial,engine:"blender",webProject:target,history:true,save:true},undefined,[],undefined)
s.guides=selectGuides(task,"web-blender").map(g=>g.id)
s.manualGuides=false
s.hints.skills=[...recommend(target,task),...s.hints.skills]
const spec=studioTask(s)
console.log("skills",spec.hints.skills)
const body=locked=>JSON.parse(requestFor({...spec,manualGuides:locked,guides:locked?["web-fiber-config"]:s.guides},"fixture").messages[0].content)
console.log("unlocked",body(false).library.length,"locked",body(true).library)
const {analyze}=mod.exports
async function run(){
 let pass
 let calls=0
 const fake=async req=>{
 const payload=JSON.parse(req.messages[0].content)
 calls++
 if(calls===1)return {content:[{type:"text",text:JSON.stringify({editor:"blender",mode:"create",skills:["web-interface"],ids:["web-fiber-config"]})}]}
 console.log("stage 2",payload.library.map(g=>g[0]))
 if(calls===2)throw Error("offline")
 const production={text:"Build an interactive configurator for a product using a single responsive catalog page. Show the user the selected color and price.",checks:"Check that choosing a color updates the swatch and product price."}
 return {content:[{type:"text",text:JSON.stringify({title:"Пример неполного результата",plan:{goal:"Каталог",checks:"Сменить цвет"},production})}]}
 }
 const args=[spec,"claude-haiku-5-5","",new AbortController().signal,"",fake]
 await assert.rejects(analyze(...args,x=>pass=x),/offline/)
 assert(pass)
 const result=await analyze(...args,undefined,pass)
 assert.equal(calls,3)
 console.log("retry, total calls",calls,"incomplete production accepted",result.hints.production?.checks.includes("product price")??false,"selected IDs",result.selected.ids)
}
run().catch(e=>{console.error(e);process.exitCode=1})

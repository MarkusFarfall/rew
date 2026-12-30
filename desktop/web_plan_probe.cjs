// Synthetic tasks, no credentials or provider access in this process.
// The test driver talks only to the public planner functions and a private stdin pipe.
const readline=require("node:readline"), lines=readline.createInterface({input:process.stdin})[Symbol.asyncIterator]()
const result=require("esbuild").buildSync({stdin:{contents:'export * from "./src/tasks";export * from "./src/nyx";export * from "./src/webMethods"',resolveDir:process.cwd()},bundle:true,platform:"node",write:false})
const mod={}
new Function("module",result.outputFiles[0].text)(mod)
const {specification,initial,analyze,studioTask,brief,recommend}=mod.exports
async function ask(body){
 console.log(JSON.stringify({body}))
 const {value,done}=await lines.next()
 if(done)throw Error("No transport")
 return JSON.parse(value)
}
async function run(){
 const {task,blender,stack}=JSON.parse((await lines.next()).value)
 const webProject={blender,stack,input:true,edit:true,build:false}
 const s=specification(task,{...initial,engine:blender?"blender":"auto",webProject},undefined,[],blender?undefined:[])
 s.hints.skills=[...recommend(webProject,task),...(blender?s.hints.skills:[])]
 if(!blender)s.hints.editor="auto"
 const result=await analyze(s,"claude-haiku-5-5","",new AbortController().signal,"",ask)
 const spec=studioTask({...s,hints:result.hints,guides:result.selected.ids})
 const prompt=brief(spec,"web-demo","{{BRIDGE_CONNECT}}",false,false,"",true)
 if(!prompt.includes("web overview")||!prompt.includes("WEB.md"))throw Error("Missing Web instructions")
 console.log(JSON.stringify({spec:JSON.parse(prompt.split("\nTASK\n").pop()),notes:result.notes,bill:result.bill}))
}
run().catch(e=>{console.log(JSON.stringify({error:e.message.slice(0,200)}));process.exitCode=1})

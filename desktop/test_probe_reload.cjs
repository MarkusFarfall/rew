// Local-only reproduction of an initial Vite reload during script download.
const probe=require("./web_probe.cjs")
const http=require("node:http")
const fs=require("node:fs")
const os=require("node:os")
const path=require("node:path")
const assert=require("node:assert/strict")
async function main(){
 const folder=fs.mkdtempSync(path.join(os.tmpdir(),"studio-reload-"))
 const dependency="/node_modules/.vite/deps/three.module-test.js"
 const server=http.createServer((req,res)=>{
   if(req.url.startsWith(dependency)){
     res.writeHead(200,{"Content-Type":"text/javascript"})
     if(req.url.endsWith("slow")){
       res.write("// loading\n")
       setTimeout(()=>res.end("window.loaded=true"),1800)
     }else res.end("window.loaded=true")
     return
   }
   res.writeHead(200,{"Content-Type":"text/html"})
   if(req.url.startsWith("/ready"))res.end('<script src="'+dependency+'?'+(req.url.endsWith("same")?"slow":"other")+'"></script><p>Ready</p>')
   else res.end('<script>setTimeout(()=>location.replace("/ready'+req.url+'"),250)</script><script src="'+dependency+'?slow"></script>')
 })
 await new Promise(resolve=>server.listen(0,"127.0.0.1",resolve))
 try{
   for(const mode of ["same","changed"]){
     const result=await probe({url:"http://127.0.0.1:"+server.address().port,path:"/"+mode,output:path.join(folder,mode+".png"),steps:[{op:"visible",selector:"p"}]})
     assert.equal(result.ok,mode==="same",JSON.stringify(result.issues))
     if(mode==="same")assert(result.timeline.some(t=>t.type==="dependency-reloaded"))
     else assert(result.issues.some(t=>t.kind==="transport"))
   }
   console.log("Vite reload and changed URL checks OK")
 }finally{server.close();fs.rmSync(folder,{recursive:true,force:true})}
}
main().catch(e=>{console.error(e);process.exitCode=1})

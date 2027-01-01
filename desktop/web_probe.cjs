// One isolated context per check. No connection to the user's browser.
const {chromium}=require("playwright-core")
const fs=require("node:fs")
const {createHash}=require("node:crypto")
const ensure=(v,msg)=>{if(!v)throw Error(msg)}
const hash=data=>createHash("sha256").update(data).digest("hex")
const clean=v=>String(v).replace(/https?:\/\/[^\s)]+/g,"[url]").replace(/(bearer\s+|sk-|token\s*[:=]\s*|password\s*[:=]\s*)\S+/gi,"[hidden]").slice(0,240)
async function probe(q){
 const start=Date.now(), base=new URL(q.url), url=new URL(q.path||"/",base)
 ensure(base.protocol==="http:"&&["127.0.0.1","localhost"].includes(base.hostname)&&base.port&&url.origin===base.origin&&!url.username&&!url.password,"local address required")
 ensure(!url.search&&!url.hash&&!/%2e|%2f|%5c|@fs|@id|(^|\/)\./i.test(url.pathname),"public page route required")
 const width=q.width??1280,height=q.height??800,steps=q.steps??[]
 ensure([width,height].every(x=>Number.isInteger(x)&&x>=240&&x<=2400)&&Array.isArray(steps)&&steps.length<=35,"invalid viewport or step count")
 // Only the validated loopback origin is allowed by the routes below.
 const launch=()=>chromium.launch({channel:"msedge",args:["--no-proxy-server"],chromiumSandbox:true,headless:true,timeout:12000})
 const browser=await launch().catch(e=>{
  if(!/closed|timed out|timeout/i.test(e.message))throw e
  return launch()
 })
 try{
  const context=await browser.newContext({viewport:{width,height},acceptDownloads:false,serviceWorkers:"block",permissions:[]})
  const result={viewport:[width,height],network:[],issues:[],steps:[]}
  let current=0
  const issue=(kind,detail)=>{
   if(["build","scene","context","decoder","empty canvas","mime","stale"].includes(kind))result.stale=true
   if(result.issues.length<25)result.issues.push({step:current,kind,detail:clean(detail)})
  }
  await context.route("**/*",route=>{
   const r=route.request(),u=new URL(r.url())
   if(u.origin!==base.origin||/\/@fs\/|\/(?:\.env|\.git)(?:\/|$)/i.test(u.pathname)||(!["GET","HEAD"].includes(r.method())&&(!q.interactive||/\b(?:purchase|checkout|transfer|payment|send|charge|delete|billing|subscribe|order|orders)\b/i.test(u.pathname.replace(/%([a-f\d]{2})/gi,(_,x)=>String.fromCharCode(parseInt(x,16))))))){
    issue("blocked",r.method()+" "+(u.origin===base.origin?u.pathname:"external"))
    return route.abort()
   }
   return route.continue()
  })
  const events=result.timeline=[]
  const record=(type,data={})=>{if(events.length<120)events.push({ms:Date.now()-start,type,step:current,...data})}
  result.hmr={connected:false,updates:0}
  await context.routeWebSocket("**/*",socket=>{
   const u=new URL(socket.url())
   if(u.protocol!=="ws:"||u.host!==base.host||!(u.pathname==="/_next/webpack-hmr"||u.pathname==="/_next/hmr"||u.pathname==="/"&&u.searchParams.has("token")))return socket.close()
   const server=socket.connectToServer()
   server.onMessage(message=>{
    try{
     const msg=JSON.parse(String(message))
     if(msg.type==="connected"||msg.action==="sync")result.hmr.connected=true
     if(msg.type==="update"||msg.action==="built"){result.hmr.updates++;record("hmr")}
     if(msg.type==="error"||msg.errors?.length)issue("build","Development server compilation failed")
    }catch{}
    socket.send(message)
   })
   socket.onMessage(message=>{
     if(q.interactive||String(message).length<100&&/ping/.test(String(message)))server.send(message)
   })
  })
  const page=await context.newPage()
  const canvases=new Map()
  let navigation=0
  page.on("framenavigated",frame=>{if(frame===page.mainFrame()){navigation++;record("navigation")}})
  context.on("page",other=>{if(other!==page)void other.close()})
  page.setDefaultTimeout(3200)
  page.on("dialog",d=>{issue("dialog",d.type());void d.dismiss()})
  page.on("pageerror",e=>issue(/draco|meshopt|ktx2|decoder/i.test(e.message)?"decoder":"exception",e.message))
  page.on("websocket",s=>{record("socket");s.on("close",()=>record("socket-close"))})
  page.on("console",m=>{if(m.type()==="error")issue("console",m.text())})
  // Vite can reload the initial document while optimizing dependencies.
  // Only an identical completed script in the replacement document can
  // supersede this abort. Never replay or discount a scenario action.
  let initialLoad=true
  const pendingScripts=[],loadedScripts=new Map(),started=new WeakMap()
  page.on("request",r=>{if(!current)started.set(r,navigation)})
  page.on("requestfailed",r=>{
   const path=new URL(r.url()).pathname, error=r.failure()?.errorText
   if(initialLoad&&r.method()==="GET"&&r.resourceType()==="script"&&error==="net::ERR_ABORTED"&&
      path.startsWith("/node_modules/.vite/deps/")&&started.has(r)&&pendingScripts.length<20){
    pendingScripts.push({url:r.url(),nav:started.get(r),path})
   }else issue("transport",path+" "+error)
  })
  page.on("requestfinished",r=>{
   if(!current&&r.method()==="GET"&&r.resourceType()==="script"&&started.get(r)===navigation&&
      new URL(r.url()).pathname.startsWith("/node_modules/.vite/deps/")){
    const response=r.existingResponse()
    if(response?.status()===200&&/javascript/i.test(response.headers()["content-type"]||""))
      loadedScripts.set(r.url(),navigation)
   }
  })
  const assets=[]
  page.on("response",r=>{
   const path=new URL(r.url()).pathname, status=r.status(), mime=(r.headers()["content-type"]||"").split(";")[0]
   if(q.expectedGLB&&status===200&&/\.glb$/i.test(path)&&assets.length<8)
    assets.push(r.body().then(bytes=>hash(bytes)===q.expectedGLB).catch(()=>false))
   if(status>=400&&/\.(glb|gltf|ktx2|wasm|png|jpg|webp|jpeg|hdr|js|mjs)$/i.test(path))result.stale=true
   if(status>=400&&/draco|meshopt|ktx2|transcoder|decoder/i.test(path))issue("decoder",status+" "+path)
   else if(status>=400)issue("http",status+" "+path)
   else if(/\.(glb|gltf|js|ktx2|wasm|png|jpg)$/i.test(path)&&mime==="text/html")issue("mime",path+" returned HTML")
   if(result.network.length<60)result.network.push({path:clean(path),status,mime:clean(mime)})
  })
  await page.addInitScript(()=>{
   window.addEventListener("webglcontextlost",()=>{window.__studioLost=true;console.error("WebGL context lost")},true)
  })
  // Only the Studio-owned static origin, before the first scenario action.
  const navigate=()=>page.goto(url.href,{waitUntil:"load",timeout:12000})
  let first
  try{first=await navigate()}catch(e){
   if(!q.staticPreview||!e.message.includes("ERR_CONNECTION_REFUSED"))throw e
  }
  if(q.staticPreview&&(!first||result.issues.some(i=>i.kind==="transport"&&i.detail.includes("ERR_CONNECTION_REFUSED")))){
   const previous=result.issues.splice(0)
   result.initialRetry={reason:"ERR_CONNECTION_REFUSED",issues:previous}
   result.network.length=0
   delete result.stale
   record("initial-retry")
   await new Promise(resolve=>setTimeout(resolve,250))
   first=await navigate()
  }
  result.documentStatus=first?.status()
  result.cropped=!!q.selector
  const scene=async (selector,min=0,framed,targets)=>{
   const target=page.locator(selector)
   await target.waitFor({state:"visible"})
   await page.waitForFunction(([s,n])=>document.querySelector(s)?.__studioRead?.()?.frame>n,[selector,min])
   return target.evaluate((el,[name,names])=>el.__studioRead(name,names),[framed,targets])
  }
  if(pendingScripts.length){
   await page.waitForLoadState("load",{timeout:3200})
  }
  initialLoad=false
  for(const script of pendingScripts){
   if(navigation>script.nav&&loadedScripts.get(script.url)===navigation)
    record("dependency-reloaded",{path:clean(script.path)})
   else issue("transport",script.path+" net::ERR_ABORTED")
  }
  for(const step of steps){
   current++
   const {op,selector,value}=step, item={op}
   ensure(typeof op==="string"&&/^[a-z]{1,12}$/.test(op),"invalid operation")
   result.steps.push(item)
   try{
    ensure(typeof op==="string","missing op")
    const loc=selector?page.locator(selector):null
    if(op==="visible")await loc.waitFor({state:"visible"})
    else if(op==="hidden")await loc.waitFor({state:"hidden"})
    else if(op==="text")await loc.filter({hasText:String(value)}).waitFor({state:"visible"})
    else if(op==="state"){
     ensure(/^data-[a-z0-9-]+$/.test(step.attr),"data attribute required")
     await loc.waitFor({state:"attached"})
     await loc.evaluate((el,[k,v])=>new Promise((resolve,reject)=>{
       const done=()=>{if(el.getAttribute(k)===v){observer.disconnect();clearTimeout(timer);resolve(true)}}
       const observer=new MutationObserver(done),timer=setTimeout(()=>{observer.disconnect();reject(Error("state mismatch"))},2600)
       observer.observe(el,{attributes:true});done()
     }),[step.attr,String(value)])
    }
    else if(op==="focus")ensure(await loc.evaluate(e=>e===document.activeElement),"focus mismatch")
    else if(op==="apart"){
     const other=page.locator(step.other)
     await Promise.all([loc.waitFor({state:"visible"}),other.waitFor({state:"visible"})])
     const [a,b]=await Promise.all([loc.boundingBox(),other.boundingBox()])
     const overlap=(k,size)=>Math.max(0,Math.min(a[k]+a[size],b[k]+b[size])-Math.max(a[k],b[k]))
     item.overlap=[overlap("x","width"),overlap("y","height")]
     ensure(Math.min(...item.overlap)<=1,"elements overlap")
    }
    else if(op==="inspect"||op==="fits"){
     item.box=await loc.evaluate(el=>{
     const r=el.getBoundingClientRect(),css=getComputedStyle(el),hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)
     const clipX=el.clientWidth>0&&el.scrollWidth>el.clientWidth+1&&["hidden","clip"].includes(css.overflowX)
     const clipY=el.clientHeight>0&&el.scrollHeight>el.clientHeight+1&&["hidden","clip"].includes(css.overflowY)
     return {x:r.x,y:r.y,width:r.width,height:r.height,display:css.display,overflow:css.overflow,pointer:css.pointerEvents,
      scrollWidth:el.scrollWidth,clientWidth:el.clientWidth,scrollHeight:el.scrollHeight,clientHeight:el.clientHeight,
      position:css.position,zIndex:css.zIndex,covered:hit?!el.contains(hit):null,hit:hit?.tagName,
      clipped:clipX||clipY,outsideX:r.left< -1||r.right>innerWidth+1}
     })
     if(op==="fits")ensure(item.box.width&&item.box.height&&!item.box.clipped&&!item.box.outsideX&&item.box.covered===false,"clipped, off screen or covered")
    }
    else if(op==="scene"){
     const element=await loc.elementHandle()
     if(step.after!==undefined){
      const last=canvases.get(step.after)
      ensure(last&&last.navigation===navigation&&await element.evaluate((a,b)=>a===b,last.element),"canvas replaced; select again")
     }
     canvases.set(current-1,{element,navigation})
     const names=step.targets
     if(names!==undefined)ensure(Array.isArray(names)&&names.length>0&&names.length<=80&&new Set(names).size===names.length&&names.every(n=>typeof n==="string"&&n.length&&n.length<=90),"invalid targets")
     item.scene=await scene(selector,step.after===undefined?0:result.steps[step.after].scene.frame,step.framed?step.object:undefined,names)
     if(names)ensure(names.every(n=>item.scene.objects.filter(o=>o.name===n).length===1),"missing or ambiguous targets")
     if(step.meshes)ensure(item.scene.visibleMeshes>0&&item.scene.calls>0&&item.scene.triangles>0&&item.scene.missingMaterials===0,"no rendered meshes or missing material")
     if(step.sameTransforms!==undefined){
      const index=step.sameTransforms,prior=result.steps[index],last=canvases.get(index)
      ensure(Number.isInteger(index)&&prior?.ok&&last?.navigation===navigation&&await element.evaluate((a,b)=>a===b,last.element)&&item.scene.frame>prior.scene.frame,"need earlier scene on same canvas and fresh frame")
      const tolerance=step.tolerance??1e-6
      ensure(Number.isFinite(tolerance)&&tolerance>=0&&tolerance<=.01,"invalid transform tolerance")
      const rows=s=>names?names.map(n=>{const a=s.objects.filter(o=>o.name===n);ensure(a.length===1,"missing or ambiguous "+n);return a[0]}):s.objects
      const before=rows(prior.scene),now=rows(item.scene)
      ensure(before.length&&before.length===now.length&&(names||[prior.scene,item.scene].every(s=>s.named===before.length)),"incomplete scene, use targets")
      const matrices=new Map(before.map(o=>[o.name,o.matrix]))
      ensure(matrices.size===before.length&&new Set(now.map(o=>o.name)).size===now.length,"duplicate names")
      item.transforms={count:now.length,maxDelta:0,tolerance}
      for(const o of now){
       const base=matrices.get(o.name)
       ensure(base?.length===16&&o.matrix?.length===16&&[...base,...o.matrix].every(Number.isFinite),"invalid matrix "+o.name)
       const delta=Math.max(...o.matrix.map((v,i)=>Math.abs(v-base[i])))
       if(delta>item.transforms.maxDelta)Object.assign(item.transforms,{maxDelta:delta,worst:o.name})
      }
      ensure(item.transforms.maxDelta<=tolerance,"transform drift "+item.transforms.worst+" "+item.transforms.maxDelta)
     }
     ensure(await element.evaluate(el=>el.isConnected&&document.visibilityState==="visible"),"canvas unavailable")
     if(step.framed)ensure(step.object&&!step.absent,"framing requires named mesh")
     if(step.object){
      const matches=item.scene.objects.filter(o=>o.name===step.object)
      ensure(matches.length===(step.absent?0:1),"ambiguous or missing object")
      if(step.framed){
       const bounds=matches[0].bounds
       ensure(bounds?.length===6,"framing unavailable for mesh or adapter version")
       ensure(bounds.every(v=>Number.isFinite(v)&&Math.abs(v)<=1),"projected bounds outside camera; inspect crop")
      }
      if(step.position)ensure(step.position.length===3&&step.position.every((v,i)=>Number.isFinite(v)&&Math.abs(matches[0].matrix[12+i]-v)<=.001),"unexpected world position")
     }
     if(step.idle){
      await page.waitForTimeout(200)
      ensure(item.scene.frame===await element.evaluate(el=>el.__studioRead().frame),"continuous redraw")
     }
     for(const k of ["sameCamera","changedCamera"])if(step[k]!==undefined){
      const prior=result.steps[step[k]]
      const pose=item.scene.pose
      ensure(Number.isInteger(step[k])&&prior?.ok&&prior.scene?.pose?.length===32&&pose?.length===32,"camera snapshot required")
      const equal=pose.every((v,i)=>Number.isFinite(v)&&Math.abs(v-prior.scene.pose[i])<=.0001)
      ensure(k==="sameCamera"?equal:!equal,k==="sameCamera"?"camera did not reset":"camera did not move")
     }
    }
    else if(op==="range"){
     ensure(Number.isInteger(step.min)&&Number.isInteger(step.max)&&step.min>=240&&step.max<=2400&&step.max>=step.min&&step.max-step.min<=320,"invalid width interval")
     item.scanned=0
     for(let w=step.min;w<=step.max;w++){
      await page.setViewportSize({width:w,height})
      await page.evaluate(()=>new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok))))
      item.scanned++
      const failed=await page.evaluate(sel=>{
       if(sel){
        const el=document.querySelector(sel)
        if(!el||!el.getClientRects().length)return "missing"
        const b=el.getBoundingClientRect()
        if(b.left< -1||b.right>innerWidth+1)return "outside"
        if(el.scrollWidth>el.clientWidth+1&&["clip","hidden"].includes(getComputedStyle(el).overflowX))return "clipped"
       }
       return document.documentElement.scrollWidth>innerWidth+1?"page overflow":null
      },selector)
      result.viewport=[w,height]
      if(failed){item.width=w;throw Error(failed+" at "+w+"px")}
     }
     await page.setViewportSize({width,height})
     result.viewport=[width,height]
    }
    else if(op==="reload")result.documentStatus=(await page.reload({waitUntil:"load",timeout:10000}))?.status()
    else{
     ensure(q.interactive,"enable test input in Studio")
     if(op==="click"||op==="double")await loc.click({clickCount:op==="double"?2:1})
     else if(op==="drag"){
      const {dx,dy}=step
      ensure([dx,dy].every(Number.isInteger)&&(dx||dy),"integer dx and dy required")
      await loc.hover()
      const box=await loc.boundingBox()
      const x=box.x+box.width/2,y=box.y+box.height/2
      ensure(x+dx>=0&&x+dx<width&&y+dy>=0&&y+dy<height,"drag outside viewport")
      await page.mouse.move(x,y)
      await page.mouse.down()
      try{await page.mouse.move(x+dx,y+dy,{steps:10})}finally{await page.mouse.up()}
     }
     else if(op==="fill"){
      ensure(await loc.evaluate(e=>e.type!=="password"&&e.type!=="file"),"sensitive input")
      await loc.fill(String(value))
     }else if(op==="hold"){
      ensure(typeof value==="string"&&/^(?:[a-zA-Z0-9]|Space|Arrow(?:Right|Left|Up|Down))$/.test(value)&&Number.isInteger(step.ms)&&step.ms>0&&step.ms<=2500,"hold requires a movement key and 1–2500 ms")
      await page.keyboard.down(value)
      try{await page.waitForTimeout(step.ms)}finally{await page.keyboard.up(value)}
     }else if(op==="key")await page.keyboard.press(value)
     else throw Error("unknown step")
    }
    record(op,{ok:true});item.ok=true
   }catch(e){
    record(op,{ok:false});item.ok=false
    const error=String(e.message)
    issue(op==="scene"?"scene":error.includes("intercepts pointer events")?"covered":"step",op+" "+(selector||"")+" "+error.split("\n")[0]);break
   }
  }
  if(!q.steps?.length && q.starter){
   await page.locator('canvas#viewer[data-ready="true"]').waitFor({state:"visible"}).catch(()=>issue("scene","starter not ready"))
  }
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true)))))
  const target=q.selector?page.locator(q.selector):page
  result.layout=await page.evaluate(()=>{
    const w=window.innerWidth
    const label=e=>e.tagName.toLowerCase()+(e.id?"#"+e.id.slice(0,60):"")
    const overflow=[]
    if(Math.max(document.body?.scrollWidth||0,document.documentElement.scrollWidth)>w+1)for(const el of document.querySelectorAll("body *")){
     const r=el.getBoundingClientRect()
     if(r.right<=w+1&&r.left>=-1)continue
     let clipped=false
     for(let p=el.parentElement;p&&p!==document.body;p=p.parentElement)if(getComputedStyle(p).overflowX!=="visible"){clipped=true;break}
     if(!clipped)overflow.push(label(el))
     if(overflow.length===8)break
    }
    return {overflow,hmr:!!document.querySelector("vite-error-overlay"),canvas:[...document.querySelectorAll("canvas")].slice(0,8).map(c=>({name:label(c),width:c.clientWidth,height:c.clientHeight}))}
  })
  if(await page.evaluate(()=>!!window.__studioLost))issue("context","WebGL context lost")
  if(result.layout.overflow.length)issue("overflow",result.layout.overflow.join(", "))
  if(result.layout.hmr)issue("build","Vite error overlay")
  for(const c of result.layout.canvas)if(!c.width||!c.height)issue("empty canvas",c.name)
  // Measure at capture time. Earlier steps may have scrolled or replaced the page.
  result.regions=[]
  if(!q.selector)for(const [i,step] of steps.entries()){
   if(result.regions.length>=8)break
   if(!["fits","inspect"].includes(step.op)||!result.steps[i]?.box)continue
   const loc=page.locator(step.selector)
   if(!await loc.isVisible().catch(()=>false))continue
   const b=await loc.boundingBox({timeout:300}).catch(()=>null)
   if(!b)continue
   const xywh=[b.x,b.y,b.width,b.height].map(Math.round)
   if(xywh.every(v=>Number.isFinite(v)&&Math.abs(v)<20000)&&b.x<width&&b.y<height&&b.x+b.width>0&&b.y+b.height>0){
    result.regions.push({step:i+1,xywh})
   }
  }
  result.performance=await page.evaluate(()=>{
   const nav=performance.getEntriesByType("navigation")[0]
   return {dom:Math.round(nav?.domContentLoadedEventEnd||0),firstPaint:Math.round(performance.getEntriesByName("first-contentful-paint")[0]?.startTime||0),resources:performance.getEntriesByType("resource").length}
  })
  const metrics=await page.evaluate(()=>{
   const c=Array.from(document.querySelectorAll("canvas")).find(c=>typeof c.__studioRead==="function")
   if(!c)return
   try{
    const s=c.__studioRead(), data={}
    for(const k of ["calls","triangles","fps","frameMs","samples","programs","visibleMeshes","missingMaterials","textures","geometries"]){
     const n=(k==="textures"||k==="geometries")?s.memory?.[k]:s[k]
     if(Number.isFinite(n)&&n>=0)data[k]=n
    }
    return data
   }catch{}
  })
  if(metrics)result.performance.scene=metrics
  const bytes=await target.screenshot({type:"png",timeout:5000})
  // Sample the composited screenshot, including WebGL with preserveDrawingBuffer=false.
  const inspector=await browser.newPage()
  result.pixels=await inspector.evaluate(async src=>{
   const img=new Image()
   img.src=src
   await img.decode()
   const canvas=document.createElement("canvas")
   canvas.width=canvas.height=64
   const ctx=canvas.getContext("2d")
   ctx.drawImage(img,0,0,64,64)
   const data=ctx.getImageData(0,0,64,64).data
   const ranges=[0,1,2].map(k=>{
    const channel=data.filter((_,i)=>i%4===k)
    return Math.max(...channel)-Math.min(...channel)
   })
   return {ranges,uniform:ranges.every(v=>v===0)}
  },"data:image/png;base64,"+bytes.toString("base64"))
  if(result.pixels.uniform&&steps.some(s=>s.op==="scene"&&s.meshes))issue("scene","uniform screenshot; inspect canvas crop")
  if(q.expectedGLB)result.assetMatched=(await Promise.all(assets)).some(Boolean)
  fs.writeFileSync(q.output,bytes,{flag:"wx"})
  result.sha256=hash(bytes);result.elapsedMs=Date.now()-start;result.ok=!result.issues.length
  return result
 }finally{await browser.close()}
}
module.exports=probe
if(require.main===module)probe(JSON.parse(fs.readFileSync(0,"utf8"))).then(r=>console.log(JSON.stringify(r))).catch(e=>{console.log(JSON.stringify({ok:false,error:clean(e.message.split("\n")[0])}));process.exitCode=1})

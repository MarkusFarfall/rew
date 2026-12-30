const assert=require("assert")
const result=require("esbuild").buildSync({stdin:{contents:'export * from "./src/presets";export * from "./src/prompts/editors";export * from "./src/prompts/direction";export * from "./src/prompts/newSkills";export * from "./src/examples";export * from "./src/prompts/build"; export * from "./src/prompts/profiles"; export * from "./src/prompts/modules";export * from "./src/prompts/kitSkills";export * from "./src/prompts/specialties"',resolveDir:process.cwd()},bundle:true,platform:"node",write:false})
const api={}
new Function("module",result.outputFiles[0].text)(api)
const {PROFILES,buildPrompt,getSections,groups,features,selected}=api.exports
let count=0
for(const profile of PROFILES) for(const lang of ['ru','en']) for(const mode of ['thin','full']) for(const save of [true,false]) for(const depth of ['fast','standard','max']) for(const all of [true,false]) {
 const id=profile.id
 const options={kitUrl:'https://test.invalid/kit',outDir:'D:/test',paid:false,scene:all,still:all,video:all,modules:all?groups:{},depth,save,mode,engine:'auto',choices:{},extraSkills:'',duration:10,fps:30,resolution:'1920×1080'}
 const input={profile,options,lang,task:'test',connection:'MCP-SECRET'}
 const t=buildPrompt(input)
 const has=key=>assert(t.includes(key),[id,lang,mode,key].join(' '))
 has(lang==='ru'?'за один сеанс':'single turn')
 has(lang==='ru'?'готовым текстом для нового чата':'ready-to-paste brief')
 has(options.kitUrl)
 assert(!t.includes('{{OUT}}')&&!t.includes('undefined'))
 assert.equal(t.split('MCP-SECRET').length,2)
 if(id==='unity-ui')has(lang==='ru'?'ПРАВИЛА РЕМЕСЛА':'CRAFT')
 if(id==='unity-code')has('FormerlySerializedAs')
 if(id==='unity-video')assert.equal(t.includes('Recorder,'),all&&save)
 if(id==='audit')assert(!t.includes('D:/test'))
 if(!save)assert(!/save_as_mainfile|mcp_final.blend/.test(t),id)
 if(id!=='audit')for(const k of selected(id,options))has(features[k][lang])
 if(lang==='en'&&/[а-яё]/i.test(t)&&!all&&save&&mode==='thin'&&depth==='max')console.log(id,t.match(/.{0,15}[а-яё].{0,30}/i)[0])
 count++
}
console.log(count)
const {kitSkills, specialties, DEFAULT_KIT_URL}=api.exports
const archive=DEFAULT_KIT_URL.split('/').pop()
const hash=require('node:crypto').createHash('sha256').update(require('node:fs').readFileSync(archive)).digest('hex')
assert.equal(new Set(kitSkills).size,120)
assert.equal(new Set(PROFILES.map(p=>p.id)).size,46)
for(const spec of specialties){
  assert(kitSkills.includes(spec.skill),spec.skill)
  const profile=PROFILES.find(p=>p.id===spec.id)
  for(const [key,ru,en] of spec.modes) for(const lang of ['ru','en']) {
    const options={kitUrl:'',outDir:'',modules:{},choices:{[spec.id]:key},mode:'full',engine:'auto',extraSkills:'',save:false}
    const t=buildPrompt({profile,options,lang,task:'test',connection:''})
    for(const expected of [spec.skill,lang==='ru'?ru:en,hash,DEFAULT_KIT_URL])assert(t.includes(expected),spec.id+' '+expected)
  }
}
console.log('Archive, skills and specialty modes OK')

for(const skill of kitSkills) assert(api.exports.examples[skill]?.every(Boolean),skill)

for(const id of api.exports.multiEngine) for(const engine of ["unity","blender","both"]) for(const lang of ["ru","en"]) for(const mode of ["full","thin"]) {
  const profile=PROFILES.find(p=>p.id===id)
  const options={kitUrl:"",outDir:"",modules:groups,choices:{},mode,engine,extraSkills:"",save:false}
  const skills=api.exports.skillsFor(id,options)
  assert.equal(skills.includes("blender-mcp"),engine!=="unity",id)
  assert.equal(skills.includes("unity-mcp-orchestrator"),engine!=="blender",id)
  if(engine!=="both") assert(!skills.some(s=>s.startsWith(engine==="unity"?"blender-":"unity-")),id)
  const prompt=buildPrompt({profile,options,lang,task:"test",connection:""})
  if(engine==="both") assert(prompt.includes(lang==="ru"?"ОБА РЕДАКТОРА":"BOTH EDITORS"),id)
  if(id==="game" && engine==="blender") assert(prompt.includes(lang==="ru"?"модальный оператор":"modal bpy operator"))
  if(id==="animation" && engine==="unity") assert(!prompt.includes("channelbag(slot)"))
  if(id==="animation" && engine==="blender") assert(!prompt.includes("Has Exit Time"))
}
console.log("Editor routing OK")

for (const profile of PROFILES) for(const lang of ["ru","en"]) for(const mode of ["full","thin"]) {
  const versions = new Set()
  for (const level of ["","strict","balanced","free"]) {
    const choices={["freedom:"+profile.id]:level,"game:dimension":"2D","game:camera":"От первого лица|First person","game:target":"WebGL"}
    const options={kitUrl:"",outDir:"",modules:{},choices,mode,engine:"unity",extraSkills:"",save:false}
    const t=buildPrompt({profile,options,lang,task:"test",connection:""})
    assert.equal(t.includes(lang==="ru"?"ПАРАМЕТРЫ ИГРЫ":"GAME DESIGN"),profile.id==="game")
    if(profile.id==="game"){
      assert(t.includes("unity-webgame") && t.includes("unity-atlas"))
      assert(!t.includes("First person")&&!t.includes("От первого лица"))
    }
    if(level==="free") assert(t.includes(lang==="ru"?"любые подходящие":"any relevant available skills"))
    assert.equal(t.includes(lang==="ru"?"СВОБОДА ДЕЙСТВИЙ":"CREATIVE CONTROL"),level==="free")
    versions.add(t)
  }
  assert.equal(versions.size,2,profile.id)
}
console.log("Freedom and game settings OK")

const observed = new Set()
function verifyKit(id,engine,choices,modules={}) {
  const active = api.exports.skillsFor(id,{engine,choices,modules,extraSkills:"",save:false})
  assert.equal(new Set(active).size, active.length)
  for(const name of active) {
    assert(kitSkills.includes(name),name)
    if(id==="game" && engine==="blender") assert(!name.startsWith("unity-"),name)
    if(id==="game" && engine==="unity") assert(!name.startsWith("blender-"),name)
    observed.add(name)
  }
  return active
}
for(const engine of ["blender","unity","both","auto"]){
  for(const [key,,,values] of api.exports.gameFields) for(const v of values) verifyKit("game",engine,{["game:"+key]:v})
  for(const p of PROFILES) verifyKit(p.id,engine,{},groups)
}
const survival=verifyKit("game","unity",{"game:dimension":"3D","game:genre":"Выживание|Survival","game:camera":"От первого лица|First person","game:target":"ПК|Desktop"})
for(const name of ["unity-first-person","unity-survival","unity-inventory","unity-worldbuilding","unity-desktop"]) assert(survival.includes(name), name)
for(const name of Object.keys(api.exports.newSkills)) assert(observed.has(name), name)
console.log("35 new skills reachable")

const {presetList,applyPreset,picked,toggleModule,allowsMultiple,available}=api.exports
const blank={kitUrl:"",outDir:"",modules:{},choices:{},mode:"full",engine:"unity",extraSkills:"",save:true}
let combos=0
for(const {id} of PROFILES) for(const engine of ["unity","blender","both"]){
  const init={...blank,engine}
  const items=presetList(id,init)
  if(!items)continue
  if(!allowsMultiple(id)){
    let o=init
    for(const item of items) {
      o=applyPreset(id,item,o)
      assert.deepEqual(picked(id,o),[item])
      assert.equal(o.choices[id],item.choice)
    }
    continue
  }
  for(let mask=0;mask<2**items.length;mask++){
    const expected=items.filter((_,i)=>mask&(1<<i))
    if(id==="unity-ui" && expected.includes(items[1]) && expected.some(p=>p.modules.includes("logic")))continue
    if(id==="quests" && (mask&3)===3)continue
    let o=init
    for(const p of expected.slice().reverse())o=applyPreset(id,p,o)
    assert.deepEqual(picked(id,o),expected,id)
    for(const p of expected) for(const k of p.modules)assert(selected(id,o).includes(k),id+" "+engine+" "+k)
    for(const p of expected){
      const after=applyPreset(id,p,o)
      assert.deepEqual(picked(id,after),expected.filter(x=>x!==p))
      const wanted=new Set(expected.filter(x=>x!==p).flatMap(x=>x.modules))
      assert.deepEqual(new Set(selected(id,after)),wanted,id+" "+engine)
    }
    combos++
  }
}
let gameState=toggleModule("game","tests",blank)
const pack=presetList("game",gameState)
for(const p of pack) gameState=applyPreset("game",p,gameState)
assert.deepEqual(new Set(selected("game",gameState)),new Set(["prototype","tests","hud","progress","combat","fx","audio"]))
const restored=JSON.parse(JSON.stringify(gameState))
assert.equal(picked("game",restored).length,3)
for(const lang of ["ru","en"]){
  const t=buildPrompt({profile:PROFILES.find(p=>p.id==="game"),options:restored,lang,task:"test",connection:""})
  for(const key of selected("game",restored))assert(t.includes(features[key][lang]))
  for(const name of ["unity-savegame","unity-combat-system","unity-abilities"])assert(t.includes(name))
}
for(const p of pack)gameState=applyPreset("game",p,gameState)
assert.deepEqual(selected("game",gameState),["tests"])
console.log(combos,"preset combinations OK")

const uiPack=presetList("unity-ui",blank)
const styled=api.exports.changeMode("unity-ui","pixel",applyPreset("unity-ui",uiPack[3],blank))
assert.equal(styled.choices["unity-ui"],"pixel")
assert.deepEqual(picked("unity-ui",styled),[uiPack[3]])
const only=applyPreset("unity-ui",uiPack[1],styled)
assert(!selected("unity-ui",only).includes("logic"))
const legacy=api.exports.migrateResults({...blank,modules:{game:["hud","progress"],animation:["rig","poses","poseLoop"]}})
assert.deepEqual(picked("game",legacy),[pack[1]])
assert.deepEqual(selected("game",applyPreset("game",pack[1],legacy)),[])
assert.equal(picked("animation",legacy).length,2)
assert(selected("animation",legacy).includes("poseLoop"))

for (const profile of PROFILES) for(const lang of ["ru","en"]) for(const mode of ["full","thin"]) for(const save of [true,false]) {
  const options={...blank,mode,save}
  const text=buildPrompt({profile,options,lang,task:"test",connection:""})
  assert(text.includes("batch --unity") && text.includes("batch --serial"),profile.id+" "+lang+" "+mode)
  assert(text.includes("work load ID") && (text.includes("work save ID") === Boolean(options.save && profile.id!=="audit")))
  assert(text.includes("python3")&&!text.includes("mcp-agent-v11.2.zip"))
  assert.equal(text.split(hash).length,2)
  assert(text.includes(DEFAULT_KIT_URL)&&text.includes(hash)&&text.includes("mcp-agent-v12.7.zip"),profile.id+" "+mode)
  assert(!text.includes("mcp-bridge-kit-v")&&!text.includes("44ff36f94af4417b87f3"))
}
console.log("Agent ZIP references OK")

// The AI may return a different editor or an incompatible skill. Preserve user scope.
const routing={}
const bundle=require("esbuild").buildSync({stdin:{contents:'export * from "./src/tasks";export * from "./src/nyx"',resolveDir:process.cwd()},bundle:true,platform:"node",write:false})
new Function("module",bundle.outputFiles[0].text)(routing)
const {specification,initial,brief,requestFor,parseHints}=routing.exports
const sample=specification("Babylon.js и Blender, реалистичный робот с физикой и шарнирами",initial)
assert.equal(sample.engine,"babylon-blender")
for(const id of ["editor","physics","joints","realism","gltf","pbr"])assert(sample.hints.skills.includes("babylon-"+id),id)
for(const model of ["glm-5.3-flash","claude-haiku-5-5"]){
  const payload=requestFor(sample,model)
  assert(payload.system.includes("babylon-physics")&&!payload.system.includes("unity-urp"))
  const hints=parseHints(JSON.stringify({editor:"unity",skills:["unity-urp","babylon-physics","bogus"],plan:{goal:"Робот",checks:"Проверить шарниры"}}),sample)
  assert.equal(hints.editor,sample.engine)
  assert(!hints.skills.includes("unity-urp")&&hints.skills.includes("babylon-joints"))
  const text=brief({...sample,hints},"t-check","",true)
  assert(text.includes(hash)&&text.includes(DEFAULT_KIT_URL)&&text.includes("connect - --backend babylon"))
}
for(const engine of ["both","unity","blender","auto"]){
  const s=specification("реалистичный робот с физикой",{...initial,engine})
  assert(!s.hints.skills.some(x=>x.startsWith("babylon-")))
  assert(!brief(s,"t-check","",true).includes("--backend babylon"))
}
console.log("Babylon routing, AI response validation and isolation OK")

const library=require("./src/library.json")
assert.equal(new Set(library.map(x=>x.id)).size,100)
for(const engine of ["blender","unity","babylon"]){
  assert.equal(library.filter(g=>g.engine===engine).length,engine==="blender"?40:30)
  for(const g of library.filter(g=>g.engine===engine)){
    const s=specification("test",{...initial,engine},undefined,[],[g.id])
    assert(brief(s,"t","").includes(g.work)&&brief(s,"t","").includes(g.check))
    const audit=specification("test",{...initial,engine,mode:"audit"},undefined,[],[g.id])
    assert(!brief(audit,"t","").includes(g.work))
    assert(!JSON.stringify(requestFor(audit,"claude-haiku-5-5")).includes(g.work))
  }
}
assert.deepEqual(specification("исправь риг локтя в Blender",initial).guides,["repair"])
assert.deepEqual(specification("BMW без интерьера",{...initial,engine:"blender"}).guides,["car"])
assert.deepEqual(specification("меню Unity",initial,undefined,[],[]).guides,[])
assert.equal(specification("test",initial,undefined,[],["hinge","car"]).engine,"babylon-blender")
console.log("100 guides, isolation, manual override and read-only mode OK")

const custom=specification("Unity кооперативная мастерская",{...initial,engine:"unity"})
const production={ids:["coop","craft"],text:"Согласуй единый источник состояния станка с сервером. Сначала резервируй материалы для двух клиентов, затем заверши только один заказ.",checks:"Проверь отмену при одновременном использовании двумя игроками."}
const adapt=(s,p)=>parseHints(JSON.stringify({editor:"unity",skills:["unity-inventory"],production:p}),s)
const tailored=adapt(custom,production)
const combined=brief({...custom,hints:tailored},"t","")
assert(combined.includes(production.text)&&combined.includes(production.checks))
assert(!combined.includes(library.find(g=>g.id==="coop").work))
const manual=specification("Unity кооперативная мастерская",initial,undefined,[],["coop"])
assert(!adapt(manual,production).production)
assert(!adapt(custom,{...production,ids:["train"]}).production)
assert(!adapt(custom,{...production,checks:""}).production)
assert(!adapt(custom,{...production,text:production.text+" MCP-CONNECT"}).production)
assert(!adapt({...custom,mode:"audit"},production).production)
for(const model of ["glm-5.3-flash","claude-haiku-5-5"]){
  const body=requestFor(manual,model)
  assert.deepEqual(JSON.parse(body.messages[0].content).library.map(x=>x[0]),["coop"])
  const autoBody=requestFor(specification("собери игру",initial),model)
  assert(Buffer.byteLength(JSON.stringify(autoBody))<80000)
}
console.log("AI selection, rewrite, manual limits and fallback OK")

for(const g of library.slice(68)){
  const settings={...initial,engine:g.engine}
  const s=specification(g.example,settings)
  assert(s.guides.includes(g.id),g.id+" missing from own example")
  const picked=specification(g.example,settings,undefined,[],[g.id])
  const transmitted=JSON.parse(requestFor(picked,"claude-haiku-5-5").messages[0].content)
  assert.deepEqual(transmitted.library,[[g.id,g.engine,g.title]])
  const detail=routing.exports.detailRequest(picked,"claude-haiku-5-5","",{editor:g.engine,mode:"create",skills:[],ids:[g.id]})
  assert.deepEqual(JSON.parse(detail.messages[0].content).library,[[g.id,g.engine,g.title,g.work,g.check]])
}
const bigBrief=adapt(custom,{...production,text:"Technical workflow. ".repeat(550),checks:"Check results. ".repeat(200)})
assert(bigBrief.production.text.length>10000)
const bilingual=brief({...custom,hints:bigBrief},"t","")
assert(bilingual.includes("Complete all of TASK.task")&&bilingual.includes("report in Russian")&&bilingual.includes(custom.task))
assert(routing.exports.journalSize({...custom,hints:bigBrief})<96000)
const selection=routing.exports.selectMaterials(JSON.stringify({ids:["craft","coop"],skills:["unity-inventory"]}),custom)
const stage=routing.exports.detailRequest(custom,"glm-5.3-flash","",selection)
assert.equal(stage.max_tokens,8192)
assert.deepEqual(JSON.parse(stage.messages[0].content).library.map(g=>g[0]),["craft","coop"])
assert(stage.system.includes("production.checks in English"))
const largest=requestFor(specification("я".repeat(7000),{...initial,engine:"babylon-blender-unity"}),"glm-5.3-flash","х".repeat(12000))
assert.equal(JSON.parse(largest.messages[0].content).library.length,100)
assert(JSON.stringify(largest).length<94000)
console.log("32 examples and three-editor planner OK",JSON.stringify(largest).length)

;(async()=>{
  const {analyze}=routing.exports
  const task=specification("Модель самолёта",{...initial,engine:"blender"})
  const args=[task,"glm-5.3-flash","",new AbortController().signal,""]
  let count=0,pass
  const fake=async body=>{
    count++
    const msg=JSON.parse(body.messages[0].content)
    assert(msg.output_contract.includes("JSON"))
    assert.equal(body.max_tokens,count===1?1350:8192)
    if(count===1) assert(!msg.skills)
    else {
      assert.deepEqual(Object.keys(msg.skills),["blender-modeler"])
      assert(msg.skills["blender-modeler"].length>=3)
      if(count===2)throw Error("offline")
    }
    return {content:[{type:"text",text:JSON.stringify(count===1?{skills:["blender-modeler"],ids:[]}:{title:"Модель самолёта",production:{text:"Verify the aircraft profile before detailing. ".repeat(4),checks:"Compare the silhouette with side and front references."},skills:["unity-ui"],plan:{goal:"Самолёт",checks:"Сверить силуэт"}})}]}
  }
  await assert.rejects(analyze(...args,fake,x=>pass=x),/2\/2.*offline/)
  const repaired=routing.exports.selectMaterials('before {"skills": invalid} {"result":{"skills":["blender-modeler",],"ids":[],}}',task)
  assert(repaired.skills.includes("blender-modeler"))
  assert(pass)
  assert(pass.selected.ids.length>0)
  for (const car of ["нужно собрать 1к1 mercedes 770 реализм","Модель Мерседеса 770"]){
    const spec=specification(car,{...initial,engine:"blender"})
    const pick=routing.exports.selectMaterials(JSON.stringify({ids:[],skills:["blender-modeler"]}),spec)
    assert.equal(pick.ids[0],"car")
    const stage2=routing.exports.detailRequest(spec,"glm-5.3-flash","",pick)
    assert.equal(JSON.parse(stage2.messages[0].content).library[0][0],"car")
    assert(stage2.system.includes("Never supply factual dimensions"))
    assert(brief(spec,"t","").includes("BEFORE writing dependent stages"))
    assert.deepEqual(routing.exports.selectMaterials(JSON.stringify({ids:[],skills:["blender-modeler"]}),{...spec,manualGuides:true,guides:[]}).ids,[])
  }
  const r=await analyze(...args,fake,undefined,pass)
  assert.equal(count,3)
  assert.equal(r.hints.title,"Модель самолёта")
  const chosen={selected:{...pass.selected,ids:["train"]},notes:[]}
  const sendBrief=obj=>analyze(...args,async()=>({content:[{type:"text",text:JSON.stringify(obj)}]}),undefined,chosen)
  await assert.rejects(sendBrief({plan:{goal:"Вагон",checks:"Проверить"}}),/Нет полного ТЗ/)
  const valid=await sendBrief({title:"Вагон",production:{text:"Model each wheel. ".repeat(200),checks:"Check wheel contacts at every frame."},plan:{goal:"Вагон"}})
  assert.deepEqual(valid.hints.production.ids,["train"])
  const g4=specification("нужно создать автомобиль mercedes g4 полностью реалистичную",{...initial,engine:"auto"})
  const broken={title:"Mercedes G-Class",production:{text:"Build a G-Class. "+"x".repeat(4846),checks:"y".repeat(1925),plan:{goal:"Модель G-Class",checks:"Сверить форму"}}}
  const raw="\x60\x60\x60json "+JSON.stringify(broken).slice(0,-1)+" \x60\x60\x60"
  const restoredG4=await analyze(g4,...args.slice(1),async()=>({content:[{type:"text",text:raw}]}),undefined,{selected:{...pass.selected,ids:["car"]},notes:[]})
  assert.equal(restoredG4.hints.production.checks.length,1925)
  assert(restoredG4.hints.production.text.includes("x".repeat(4846)))
  assert.equal(restoredG4.hints.plan.goal,"Модель Mercedes G4")
  assert.equal(restoredG4.hints.title,"Mercedes G4")
  assert(!JSON.stringify(restoredG4.hints).includes("G-Class"))
  assert.deepEqual(r.hints.skills,["blender-modeler"])
  assert.throws(()=>routing.exports.selectMaterials('{"skills":["unknown"]}',task))
  console.log("Two stages, retry and selection lock OK")
})().catch(e=>{console.error(e);process.exitCode=1})

for (const blender of [false,true]){
  const webProject={stack:["three","@react-three/fiber"],input:true,edit:true,build:false,blender}
  const webSpec=specification("Проверь игру в браузере", {...initial,webProject,engine:blender?"blender":"auto"},undefined,[],blender?undefined:[])
  const {selectMaterials,detailRequest,studioTask}=routing.exports
  const pass=selectMaterials(JSON.stringify({mode:"edit",editor:"unity",ids:[],skills:["unity-urp","web-game"]}),webSpec)
  assert(pass.skills.includes("web-game")&&pass.skills.includes("web-fiber"))
  assert(!pass.skills.includes("unity-urp"))
  assert.equal(pass.skills.includes("web-glb"),blender)
  const missing={...webSpec,mode:"edit",manualGuides:true,guides:[],webProject:{...webProject,input:false,edit:false}}
  const prod={ids:[],text:"Preserve the current game and check its UI. ".repeat(4).trim(),checks:"Check the score indicator and the reset screen."}
  const notes=[]
  const recovered=parseHints(JSON.stringify({...pass,production:prod}),missing,notes)
  assert.deepEqual(recovered.production,prod)
  assert(recovered.plan.scope.includes("для чтения")&&recovered.plan.scope.includes("Без ввода"))
  assert(notes.some(x=>x.includes("локально")))
  assert.equal(parseHints(JSON.stringify({...pass,production:prod,plan:{goal:"Цель модели"}}),missing).plan.goal,"Цель модели")
  assert.equal(parseHints(JSON.stringify({...pass,production:prod}),{...missing,mode:"audit"}).plan,undefined)
  const model="glm-5.3-flash"
  assert(requestFor(webSpec,model).system.includes("web-interface"))
  assert(detailRequest(webSpec,model,"",pass).system.includes("web overview"))
  const task=studioTask({...webSpec,hints:{...webSpec.hints,editor:pass.editor,skills:pass.skills}})
  for (const resume of [false,true]){
    const prompt=brief(task,"t-demo","{{BRIDGE_CONNECT}}",false,resume,"",true)
    assert(prompt.includes("mcp-agent-v")&&prompt.includes("WEB.md")&&prompt.includes("web overview"))
    assert(prompt.includes("web_checks")&&prompt.includes("checkpoints.review.tests")&&!prompt.includes("On each visual session mark include review_stage, review_frames"))
    assert(prompt.includes(blender?"Use Blender for requested assets":"No native editor access"))
  }
}
console.log("Web-only and Web + Blender selection, planning and handoff OK")

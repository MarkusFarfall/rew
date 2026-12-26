const assert=require("assert")
const result=require("esbuild").buildSync({stdin:{contents:'export * from "./src/prompts/editors";export * from "./src/prompts/direction";export * from "./src/prompts/newSkills";export * from "./src/examples";export * from "./src/prompts/build"; export * from "./src/prompts/profiles"; export * from "./src/prompts/modules";export * from "./src/prompts/kitSkills";export * from "./src/prompts/specialties"',resolveDir:process.cwd()},bundle:true,platform:"node",write:false})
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

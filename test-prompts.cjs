const assert=require("assert")
const result=require("esbuild").buildSync({stdin:{contents:'export * from "./src/examples";export * from "./src/prompts/build"; export * from "./src/prompts/profiles"; export * from "./src/prompts/modules";export * from "./src/prompts/kitSkills";export * from "./src/prompts/specialties"',resolveDir:process.cwd()},bundle:true,platform:"node",write:false})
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
assert.equal(new Set(kitSkills).size,85)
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

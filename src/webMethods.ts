import {intent} from "./webPlan"
import skills from "./webSkills.json"
import guides from "./webGuides.json"

const specialists=guides.filter(g=>Object.prototype.hasOwnProperty.call(skills,g.id))
 .map(g=>({id:g.id,match:new RegExp(g.pattern,"iu")}))
export type WebTarget={stack:string[],blender:boolean,edit:boolean,input:boolean,build:boolean,environment?:boolean,commands?:boolean}
export const methods: Record<string,string>=Object.fromEntries(Object.entries(skills).map(([id,v])=>[id,v.tip+" "+v.check]))
export function recommend(t:WebTarget,task:string){
 task=intent(task)
 const three=t.blender||t.stack.includes("three")||/three|3д|3d|glb|gltf|r3f/i.test(task)
 const fiber=t.stack.includes("@react-three/fiber")||/fiber|r3f/i.test(task)
 const next=t.stack.includes("next")||/next[. ]?js|next\b|некст/i.test(task)
 const vite=t.stack.includes("vite")||/vite|вайт/i.test(task)
 const matched=specialists.filter(g=>g.match.test(task)).map(g=>g.id).slice(0,4)
 return [t.environment&&"web-npm","web-interface",...matched,vite&&"web-vite",next&&"web-next",(next||fiber||t.stack.includes("react")||/react|реакт/i.test(task))&&"web-react",
 /витест|тест|vitest|регресс|test/i.test(task)&&"web-vitest",/webgpu|\btsl\b/i.test(task)&&"web-webgpu",/оптимиз|быстр|медлен|performance|vitals/i.test(task)&&"web-vitals",/клавиат|доступност|accessib|a11y/i.test(task)&&"web-access",/исправ|баг|ошиб|fix|debug|не работ/i.test(task)&&"web-debug",three&&"web-three",fiber&&"web-fiber",t.blender&&"web-glb",/игр|game|уровен|player/i.test(task)&&"web-game",/git|пуш|deploy|опублик/i.test(task)&&"web-release"].filter(Boolean).slice(0,12) as string[]
}
export function webInstructions(t:WebTarget,skills:string[]){
 return [
  "PRIMARY TARGET: the Web project bound to this Studio task. Read WEB.md. After session begin or resume run python mcp.py web overview. Use only its granted operations. Do not substitute a sandbox, Unity or Babylon. Ignore unrelated editor defaults.",
  t.blender?"Use Blender for requested assets and Web for integration. Use web link to bind the saved source and exported asset by hash. Verify the exported artifact in the actual browser.":"No native editor access in this task. Work only on the selected Web project.",
  t.edit?"Read current hashes first. Apply small reversible batches with unique job IDs. Check status before retrying.":"Read-only project. Do not change files.",
  t.input?"Use test data only. Never trigger real payments, messages, sign-ins or irreversible operations.":"No browser input or form submission. Report untested interactions.",
  t.environment?"Autonomous environment granted. Inspect web overview. In an empty folder use python mcp.py web deps JOB with JSON template vite, react, three, fiber, next or next-fiber. For existing npm projects use deps with add, dev or remove arrays. Run web server JOB to start and bind localhost. Use web run JOB with a named test script. Stop before changing dependencies or building Next. Restart after verification. Follow WEB.md. Leave a working preview.":"Environment management is not granted.",
  t.commands&&t.environment?"Project commands granted. Confirm commands=true in web overview. For other dependencies, workspace installs, code generation or tools use web exec JOB @command.json with argv and optional relative cwd. Respect lockfiles. Stop on failure, inspect output and partial changes.":"No direct tool execution.",
  t.build?"Use web build JOB on the approved Vite or Next.js project. Record non-sensitive checks with record=true and run web replay NEW OLD shot.png JOB against production.":"Build commands are not authorized on the PC.",
  ...skills.filter(k=>methods[k]).map(k=>methods[k]),
  "Use web overview audit for entry points and prior checks. Use web check for targeted changes, web matrix for responsive milestones. For named exported meshes use web publish-model. Verify the intended route, loaded asset, object identity and framing. On meaningful visual stages send session mark with web_checks (job IDs) and review_stage. Read session inbox and verify each finding. Use critic_progress with web_check for corrected evidence. No repeated uploads. A failed browser action is unresolved even if the page looks correct. When an outcome depends on a transition, include the smallest useful before/after sequence and explain the objects and observed state in checkpoints.review.features and checkpoints.review.tests. Inspect small disputed areas using inspect or fits. Do not put private DOM text, paths or secrets in review notes.",
  "For each stage distinguish applied changes from verified outcomes. Preserve the test scenario, job IDs and remaining issues in session mark. A screenshot is not proof of working logic."
 ].join("\n")
}

export type WebTarget={stack:string[],blender:boolean,edit:boolean,input:boolean,build:boolean}
export const methods: Record<string,string>={
 "web-interface":"Use the existing design system. Verify real routes, loading, empty, success, error and recovery states. Inspect the hit target and focus order. Test narrow and wide layouts.",
 "web-debug":"Reproduce before editing. Separate DOM obstruction, exceptions, transport failures, HTTP errors and false success. Assert persisted state after reload with test data. Retest neighboring actions.",
 "web-three":"Use the project's actual Three.js version and render loop. Check canvas dimensions and pixel ratio, color spaces, lighting, loaded resources, draw counts, resize, controls and disposal. Verify motion by comparing frames and world matrices.",
 "web-fiber":"Keep hooks under Canvas. Preserve shared cached resources, avoid React state per frame, invalidate after imperative changes in demand mode. Confirm a fresh frame after input and idle stability.",
 "web-glb":"Preserve the editable Blender source. Confirm scale, pivots, names, independent materials and action clips before export. Inspect the delivered GLB, load via the real app, verify interactions and return to rest.",
 "web-game":"Play via player inputs. Exercise failure, retry, transitions, duplicate triggers, collision, scoring and reset. Assert visible state and movement. Do not set victory state directly. For a disputed interaction, show a short ordered sequence at the same viewport (before, action result, return if relevant). In checkpoints.review.features identify visible actors and the HUD meaning. In checkpoints.review.tests give actual state transitions, inventory counts, and separately tested negative cases. Avoid full playthrough screenshot dumps.",
 "web-release":"Check the exact branch and diff. Verify production assets and direct entry in a clean build. Never publish without explicit task authorization. Report the actual verified commit or the remaining blocker."
}
export function recommend(t:WebTarget,task:string){
 const three=t.blender||t.stack.includes("three")||/three|3д|3d|glb|gltf|r3f/i.test(task)
 return ["web-interface",/исправ|баг|ошиб|fix|debug|не работ/i.test(task)&&"web-debug",three&&"web-three",t.stack.includes("@react-three/fiber")&&"web-fiber",t.blender&&"web-glb",/игр|game|уровен|player/i.test(task)&&"web-game",/git|пуш|deploy|опублик/i.test(task)&&"web-release"].filter(Boolean) as string[]
}
export function webInstructions(t:WebTarget,skills:string[]){
 return [
  "PRIMARY TARGET: the Web project bound to this Studio task. Read WEB.md. After session begin or resume run python mcp.py web overview. Use only its granted operations. Do not substitute a sandbox, Unity or Babylon. Ignore unrelated editor defaults.",
  t.blender?"Use Blender for requested assets and Web for integration. Use web link to bind the saved source and exported asset by hash. Verify the exported artifact in the actual browser.":"No native editor access in this task. Work only on the selected Web project.",
  t.edit?"Read current hashes first. Apply small reversible batches with unique job IDs. Check status before retrying.":"Read-only project. Do not change files.",
  t.input?"Use test data only. Never trigger real payments, messages, sign-ins or irreversible operations.":"No browser input or form submission. Report untested interactions.",
  t.build?"Use web build JOB on the approved Vite or Next.js project. Record non-sensitive checks with record=true and run web replay NEW OLD shot.png JOB against production.":"Build commands are not authorized on the PC.",
  ...skills.filter(k=>methods[k]).map(k=>methods[k]),
  "Use web overview audit for entry points and prior checks. Use web check for targeted changes, web matrix for responsive milestones. For named exported meshes use web publish-model. Verify the intended route, loaded asset, object identity and framing. On meaningful visual stages send session mark with web_checks (job IDs) and review_stage. Read session inbox and verify each finding. Use critic_progress with web_check for corrected evidence. No repeated uploads. A failed browser action is unresolved even if the page looks correct. When an outcome depends on a transition, include the smallest useful before/after sequence and explain the objects and observed state in checkpoints.review.features and checkpoints.review.tests. Inspect small disputed areas using inspect or fits. Do not put private DOM text, paths or secrets in review notes.",
  "For each stage distinguish applied changes from verified outcomes. Preserve the test scenario, job IDs and remaining issues in session mark. A screenshot is not proof of working logic."
 ].join("\n")
}

const assert = require("node:assert/strict");
const js = require("esbuild").buildSync({
  entryPoints: ["src/tasks.ts"],
  bundle: true,
  platform: "node",
  write: false,
});
const m = {};
new Function("module", js.outputFiles[0].text)(m);
const { specification, initial, brief, route } = m.exports;
const entries = require("./src/routes.json");
assert.equal(new Set(entries.flatMap((e) => e.skills)).size, 140);
const tasks = [
  [
    "Сгенерируй очень реалистичную модель самолёта и создай 3д сцену ещё с ним красивую",
    "blender",
    ["blender-modeler", "blender-pbr-materials", "blender-environment-kits"],
  ],
  [
    "В Unity мне нужно проправить интерфейс и добавить эффектов анимаций, чтобы ворона анимировалась красиво, она щас статичное изображение, придумай логику клика",
    "unity",
    [
      "unity-ui-ugui",
      "unity-vfx",
      "unity-sprite-motion",
      "unity-script-architecture",
    ],
  ],
  [
    "Сними фильм в Blender про этот самолёт",
    "blender",
    ["blender-boards", "blender-animation", "blender-rendering"],
  ],
  ["Перенеси из Blender в Unity", "both", ["blender-to-unity"]],
];
for (const [task, editor, expected] of tasks) {
  const spec = specification(task, initial);
  assert.equal(spec.hints.editor, editor);
  if (task.includes("ворона"))
    assert(!spec.hints.skills.includes("unity-worldbuilding"));
  for (const name of expected) assert(spec.hints.skills.includes(name), name);
  const t = brief(spec, "test", "secret");
  console.log(editor, spec.hints.skills, t.length);
  assert.equal(t.split("secret").length, 2);
  assert.deepEqual(
    JSON.parse(t.split("TASK\n").at(-1)),
    JSON.parse(JSON.stringify(spec)),
  );
  assert.match(t, /Проверенное качество важнее/);
  assert.match(t, /После таймаута/);
  assert.match(t, /каждый открытый пункт/);
  assert.match(t, /проверь повторно/);
  for (const en of [false, true]) {
    const audit = brief(specification(task, {...initial,mode:"audit"}), "id", "", en);
    assert.match(audit, en ? /READ-ONLY AUDIT/ : /ТОЛЬКО АУДИТ/);
    assert.doesNotMatch(audit, /session begin|review_frames|Fix confirmed|Исправь подтверждённые|собери рабочую/);
    const dry = brief(specification(task, {...initial,save:false}), "id", "", en);
    assert.match(dry, /save=false/);
    const resumed = brief({...spec,paid:true,source:{id:"old",rev:1}}, "id", "", en, true);
    assert.match(resumed, /session resume id/);
    assert.doesNotMatch(resumed, /work load|session begin/);
    assert.match(resumed, en ? /No paid services/ : /Платные сервисы запрещены/);
  }
  for (const save of [false, true])
    for (const history of [false, true]) {
      const opts = specification(task, { ...initial, save, history });
      assert.equal(opts.backup, save);
      assert.equal(brief(opts, "test", "").includes("session begin"), history);
    }
}
const audit = specification("fix", { ...initial, mode: "audit", paid: true });
assert(!audit.history && !audit.save && !audit.paid && !audit.backup);
assert.equal(
  route("сделай самолет в blender", { ...initial, engine: "unity" }).engine,
  "unity",
);
assert.equal(
  route("модель самолета чтобы потом снять фильм", initial).candidates.some(
    (x) => x.title === "Кино и монтаж",
  ),
  false,
);
const ai = {};
new Function(
  "module",
  require("esbuild").buildSync({
    stdin:{contents:require("node:fs").readFileSync("src/nyx.ts","utf8")+"\nexport { transport };",loader:"ts",resolveDir:require("node:path").resolve("src")},
    bundle: true,
    platform: "node",
    write: false,
  }).outputFiles[0].text,
)(ai);
const { cost, requestFor, parseHints, sensitive } = ai.exports;

// Studio applies permissions and skill constraints before delivery.
{
  const {studioTask,studioSkills,verifyAssemblyPlan,readOnlyRequest}=m.exports;
  const task=specification("Исправь меню",{...initial,paid:true});
  assert(readOnlyRequest("Только анализ проекта Unity"));
  assert(readOnlyRequest("Проверь, ничего не меняй."));
  assert(!readOnlyRequest("Обнови текст без правок других файлов"));
  assert(!readOnlyRequest("Ничего не меняй кроме меню"));
  const audit=studioTask({...task,hints:{...task.hints,mode:"audit"}});
  assert.equal(audit.mode,"audit");
  assert(!audit.save&&!audit.paid&&!audit.history&&!audit.backup);
  for(const quality of ["quick","standard","maximum"]){
    const text=brief(studioTask({...task,quality,freedom:"creative"}),"test","",false,false,"",true);
    assert(text.includes("Creative latitude"));
    assert(text.includes({quick:"Quick pass",standard:"Standard pass",maximum:"Maximum craftsmanship"}[quality]));
  }
  const rig="В Blender доработай риг попугая. Никаких рендеров.";
  const wrong=["blender-lighting-lookdev","blender-rendering","blender-mcp"];
  assert.deepEqual(studioSkills(rig,"blender",wrong),["blender-character-rigging","blender-mcp"]);
  assert.deepEqual(studioSkills("Измени освещение без рендера","blender",wrong),["blender-lighting-lookdev","blender-mcp"]);
  assert.deepEqual(studioSkills(rig,"unity",["unity-animation"]),["unity-animation"]);
  const spec=specification(rig,{...initial,engine:"blender"},undefined,["refs/private.png"]);
  const local=studioTask(spec);
  assert(local.hints.skills.includes("blender-character-rigging"));
  assert(!local.hints.skills.includes("blender-rendering"));
  const prompt=brief(local,"test","",false,false,"",true);
  assert(prompt.includes("Do not launch renders")&&!prompt.includes("12 samples"));
  const detail=ai.exports.detailRequest(local,"claude-haiku-5-5","",{...local.hints,ids:[]},false,true);
  assert(detail.system.includes("Attachment count: 1"));
  assert(!JSON.stringify(detail).includes("private.png"));
  const check=(task,text)=>{
    const hints={editor:"blender",mode:"create",production:{ids:["car"],text,checks:""}};
    verifyAssemblyPlan({task},hints,[],"");
    return hints.production.text;
  };
  assert.equal(check("Модель по фото","Fit all four wheels"),"Fit all verified road wheels");
  assert.equal(check("Машина на четырёх колёсах","Fit four wheels"),"Fit four wheels");
  assert.equal(check("Модель по фото","Inspect all four corners of the panel"),"Inspect all four corners of the panel");
  assert(check("Модель по фото","Model W131").includes("Unverified identifiers"));
  assert.equal(check("Модель W131","Model W131"),"Model W131");
}
const fixed = specification(
  "fix",
  { ...initial, engine: "unity", mode: "edit" },
  { id: "hidden", rev: 1, title: "secret" },
  ["private.png"],
);
assert(
  !/hidden|private.png/.test(
    JSON.stringify(requestFor(fixed, "glm-5.3-flash")),
  ),
);
assert.deepEqual(
  parseHints(
    JSON.stringify({
      editor: "both",
      mode: "create",
      skills: ["unity-vfx", "unity-vfx", "fake", "blender-modeler"],
    }),
    fixed,
  ),
  { editor: "unity", mode: "edit", skills: ["unity-vfx"] },
);
assert.throws(() => parseHints('{"skills":["fake"]}', fixed));
assert(sensitive("MCP-CONNECT https://example.invalid"));
assert(sensitive("sk-example-placeholder"));
assert.equal(cost("claude-haiku-5-5", 1500, 250), 0.000275);
assert.equal(cost("glm-5.3-flash", 1500, 250), 0.00035);
const plan = Object.fromEntries(
  [
    "goal",
    "priority",
    "steps",
    "checks",
    "reason",
    "strategy",
    "scope",
    "conflicts",
  ].map((k) => [k, "test " + k]),
);
assert.deepEqual(
  parseHints(
    JSON.stringify({
      editor: "unity",
      mode: "edit",
      skills: ["unity-urp"],
      plan,
    }),
    fixed,
  ).plan,
  plan,
);
assert.throws(() =>
  parseHints(
    JSON.stringify({
      editor: "unity",
      mode: "edit",
      skills: ["unity-urp", "unity-hdrp"],
    }),
    fixed,
  ),
);
assert(
  JSON.stringify(requestFor(fixed, "glm-5.3-flash", "scene mock")).includes(
    "scene mock",
  ),
);
async function testResponses() {
  const s = specification("Make a Unity game", initial);
  const ok = {
    editor: "Unity",
    skills: ["unity-worldbuilding", "unity-inventory"],
  };
  const payload = JSON.stringify(ok);
  const msg = (text) => ({ content: [{ type: "text", text }] });
  let count = 0;
  const key = "test-secret-nyx-only";
  const run = (data) => {
    global.fetch = async (url) => {
      if(url.endsWith("/models")) return Response.json({data:[{id:"claude-haiku-5-5"},{id:"glm-5.3"}]});
      count++;
      return new Response(JSON.stringify(data));
    };
    return ai.exports.transport(
      requestFor(s,"claude-haiku-5-5"),s,
      "claude-haiku-5-5",
      key,
      new AbortController().signal, "",
    ).then(r=>({...r,hints:parseHints(r.raw,s,r.notes)}));
  };
  for (const data of [
    msg(payload),
    msg("Plan: " + payload),
    msg(payload.slice(0, -1)),
    { choices: [{ message: { content: payload } }] },
  ]) {
    const result = await run(data);
    assert.deepEqual(result.hints.skills, ok.skills);
    assert.equal(result.hints.editor, "unity");
  }
  const recovered = await run({
    ...msg(payload.slice(0, -1) + ',"plan":{"goal":"safe","steps":"unfinished'),
    stop_reason: "max_tokens",
  });
  assert.equal(recovered.hints.plan.goal, "safe");
  assert.equal(recovered.hints.plan.steps, "");
  assert.match(recovered.notes.join(" "), /лимита/);
  const local = await run(
    msg(JSON.stringify({ skills: ["unknown"], plan: { goal: "keep" } })),
  );
  assert.equal(local.hints.plan.goal, "keep");
  assert(!local.hints.skills.includes("unknown"));
  await assert.rejects(run({ content: [{ type: "thinking" }] }), /текстовый/);
  await assert.rejects(
    run(msg('{"skills":["fake"]}')),
    (e) => e.message.includes("каталога"),
  );
  await assert.rejects(
    run(msg(key)),
    (e) => !e.raw && !e.message.includes(key),
  );
  global.fetch = async (url) => {
    if(!url.endsWith("/models")) count++;
    return Response.json({data:[{id:"claude-haiku-5-5"},{id:"glm-5.3-flash"}]});
  };
  await assert.rejects(ai.exports.analyze(s,"claude-haiku-5-5",key,new AbortController().signal),/AUTO-V2/);
  assert.equal(count, 9);
  console.log("9 Nyxos fixtures OK");
}
testResponses().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});

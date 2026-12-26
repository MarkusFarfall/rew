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
assert.equal(new Set(entries.flatMap((e) => e.skills)).size, 120);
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
  assert(t.length < 3000);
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

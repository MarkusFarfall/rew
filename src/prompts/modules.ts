import { allowsMultiple, effectiveKeys, picked } from "../presets";
import {recommendations} from "./routing";
import { freedom } from "./direction";
import { multiEngine, variants } from "./editors";
import { specialties } from "./specialties";
import type { Options } from "./profiles";
import { s, type Section } from "./shared";

function feature(label: string, skill: string, ru: string, en: string) {
  return { label, skill, ru, en };
}

export const features = {
  prototype: feature("Прототип", "", "Сначала собери играбельный прототип одного уровня с полным игровым циклом. Встрой выбранные дополнения в этот же прототип.", "Build a playable one-level prototype with a complete game loop. Integrate selected extras in the same prototype."),
  layout: feature("План уровня", "", "Разметь старт, цель, маршруты и ориентиры до детализации уровня.", "Block out spawn, goal, routes and landmarks before detailing the level."),
  patrol: feature("Патруль", "", "Настрой точки маршрута, остановки, обнаружение и возврат после потери цели.", "Set patrol points, waits, detection and return after losing the target."),
  controls: feature("Управление", "unity-physics-movement", "Настрой движение и камеру, проверь смену направления и потерю фокуса.", "Set up movement and camera. Test reversals and focus loss."),
  overview: feature("Общий обзор", "", "Проведи общий обзор без изменений.", "Perform a read-only overview."),
  diagnosis: feature("По описанию", "", "Воспроизведи описанный симптом и проверь причину на минимальном примере.", "Reproduce the reported symptom and isolate its cause in a minimal case."),
  visualOnly: feature("Только оформление", "", "Сохрани существующие действия и привязки, не добавляй игровую логику.", "Preserve existing actions and bindings, do not add gameplay logic."),
  recipes: feature("Рецепты", "unity-inventory", "Проверь крафт из нескольких стеков и отказ при нехватке места.", "Test crafting across stacks and failure when space is insufficient."),
  trade: feature("Торговля", "unity-inventory", "Проведи обмен атомарно, проверь баланс и отмену покупки.", "Commit trades atomically and verify balance and cancellation."),
  combo: feature("Комбо", "unity-combat-system", "Задай окно буфера ввода и проверь сброс цепочки после паузы.", "Define input buffering and test combo reset after a gap."),
  guard: feature("Блок и парирование", "unity-combat-system", "Проверь границы окна парирования и удар со спины.", "Check parry window boundaries and a hit from behind."),
  suspension: feature("Подвеска", "unity-vehicle", "Проверь ход колёс и сжатие в покое и на кочках.", "Check wheel travel and compression at rest and over bumps."),
  chase: feature("Камера погони", "unity-vehicle", "Настрой плавное следование и устранение перекрытий камерой стен.", "Smooth camera follow and prevent wall clipping."),
  branches: feature("Варианты ответа", "unity-quests", "Проверь доступность ответов при разных флагах задания.", "Test dialogue availability across quest flags."),
  rewards: feature("Награды", "unity-quests", "Проверь защиту от повторной награды при перезагрузке.", "Test reward deduplication after reload."),
  memory: feature("Память и GC", "unity-optimization", "Сравни аллокации и удерживаемую память после трёх перезапусков.", "Compare allocations and retained memory after three restarts."),
  batches: feature("Отрисовка", "unity-optimization", "Измерь batches, SetPass и видимые треугольники на одном ракурсе.", "Measure batches, SetPass and visible triangles at one viewpoint."),
  pool: feature("Пул эффектов", "unity-vfx", "При возврате сбрасывай частицы, таймеры и подписки.", "Reset particles, timers and subscriptions on return."),
  trails: feature("Шлейфы", "unity-vfx", "Проверь обрывы следа и очистку при повторном использовании.", "Check trail discontinuities and cleanup on reuse."),
  furniture: feature("Мебель", "blender-architecture", "Расставь мебель по масштабу, проверь проходы и открывание ящиков.", "Place furniture to scale and check passages and drawer clearance."),
  daylight: feature("Дневной свет", "blender-architecture", "Проверь направление солнца и детали у ярких окон.", "Verify sun direction and highlight detail near windows."),
  angles: feature("Серия ракурсов", "blender-product", "Добавь фронтальный, боковой и трёхчетвертной кадры с одинаковой экспозицией.", "Add front, side and three-quarter views at matching exposure."),
  alpha: feature("Прозрачный фон", "blender-product", "Проверь RGBA на чёрном и белом фоне, исключи ореолы.", "Inspect RGBA on black and white backgrounds for halos."),
  logic: feature("Игровая логика", "unity-script-architecture", "Свяжи действия с реальными игровыми данными, проверь повторное открытие и отсутствие двойных событий.", "Bind actions to real gameplay data, reopen and check for duplicate events."),
  motion: feature("Переходы UI", "unity-animation", "Переходы 120–250 мс, без блокировки ввода. Проверь на паузе.", "Use 120–250 ms transitions, keep input responsive and test while paused."),
  audio: feature("Звук", "unity-audio", "Подключи доступные звуки к событиям через микшер. Проверь синхронизацию и повторные вызовы.", "Route available sounds through the mixer. Check sync and repeated triggers."),
  mobile: feature("Мобильная адаптация", "unity-ui-ugui", "Учти safe area, ориентацию и касания. Проверь края экрана и цели для пальца.", "Test safe areas, orientation, edge controls and touch targets."),
  pad: feature("Геймпад и клавиатура", "unity-ui-ugui", "Настрой начальный фокус, порядок обхода, возврат Esc/B и восстановление выбора.", "Set initial focus, traversal, Esc/B back and focus restoration."),
  locale: feature("Локализация", "unity-serialized-data", "Вынеси строки в систему проекта. Проверь глифы и расширение текста на 40%.", "Use project string tables, check glyphs and 40% text expansion."),
  matrix: feature("Матрица разрешений", "", "Сравни Game View 1280×720, 1920×1080 и 2560×1080. Верни исходный размер.", "Compare Game View at 1280×720, 1920×1080 and 2560×1080. Restore the original size."),
  integrate: feature("Интеграция в сцену", "unity-scene-hierarchy", "Подключи компоненты в целевой сцене, заполни ссылки и проверь повторный запуск.", "Wire components and references in the target scene and test restart."),
  demo: feature("Демо-сцена", "unity-scene-loading", "Собери изолированную демонстрацию с камерой, входом и сбросом без изменения стартовой сцены.", "Build an isolated demo with a camera, entry point and reset. Preserve the startup scene."),
  input: feature("Управление", "unity-script-architecture", "Используй систему ввода проекта. Проверь удержание, отпускание и потерю фокуса.", "Use project input. Test hold, release and loss of focus."),
  physics: feature("Физика", "unity-physics-movement", "Согласуй движение с физическим шагом. Проверь столкновения, склоны и низкий FPS.", "Match movement to the physics step. Check collisions, slopes and low FPS."),
  animator: feature("Animator", "unity-animation", "Настрой параметры, переходы и прерывания. Проверь вход, выход и повтор состояния.", "Wire parameters, transitions and interruptions. Test entry, exit and re-entry."),
  fx: feature("VFX", "unity-rendering", "Привяжи эффекты к событиям, проверь очистку и повторный запуск.", "Bind effects to events, verify cleanup and retriggering."),
  hud: feature("HUD", "unity-ui-ugui", "Привяжи HUD к состоянию игры. Проверь начальные, предельные значения и сброс.", "Bind HUD to game state. Test initial values, limits and reset."),
  progress: feature("Прогресс", "unity-serialized-data", "Добавь версию данных, загрузку и восстановление при отсутствии сохранения. Проверь повторный вход.", "Version progress data, load it and handle missing saves. Test re-entry."),
  tests: feature("Автотесты", "unity-mcp-orchestrator", "Покрой обычный и граничный сценарии. Запусти run_tests, дождись get_test_job и сообщи результат.", "Cover normal and edge cases. Run run_tests, poll get_test_job and report results."),
  perf: feature("Профилирование", "unity-mcp-orchestrator", "Сравни время кадра и GC в одинаковом сценарии до и после. Приведи реальные измерения.", "Compare frame times and GC in the same scenario before and after. Report measured values."),
  uv: feature("Ретопология и UV", "blender-retopology-uv", "Сохрани силуэт, проверь плотность UV и растяжение шахматной сеткой.", "Preserve silhouette and check texel density and checker distortion."),
  bake: feature("Запекание карт", "blender-texture-baking", "Запеки нужные карты, проверь швы и ориентацию нормалей в Unity.", "Bake required maps, verify seams and normal orientation in Unity."),
  lod: feature("LOD", "blender-game-optimization", "Создай уровни детализации и проверь переключение по расстоянию в LODGroup.", "Create LODs and verify LODGroup transitions at distance."),
  collider: feature("Коллайдеры", "unity-tags-layers", "Подбери простые формы и слои, проверь контакты в Play Mode.", "Choose simple collision shapes and layers, verify contacts in Play Mode."),
  prefab: feature("Префаб", "unity-prefabs", "Создай редактируемый префаб. Проверь новый экземпляр и отсутствие потерянных ссылок.", "Create an editable prefab and inspect a fresh instance for missing references."),
  light: feature("Освещение", "unity-rendering", "Настрой ключевой и заполняющий свет, экспозицию, тени и отражения. Сравни один ракурс до и после.", "Tune key, fill, exposure, shadows and reflections. Compare the same angle before and after."),
  materials: feature("Материалы", "unity-rendering", "Проверь цветовые пространства, карты нормалей и отклик материалов на свет.", "Check colour spaces, normal maps and material response to light."),
  post: feature("Постобработка", "unity-rendering", "Настрой тональную компрессию и цвет под текущий пайплайн, проверь пересветы.", "Tune tone mapping and colour for the current pipeline. Check clipping."),
  timeline: feature("Timeline", "unity-animation", "Проверь com.unity.timeline, собери треки и привязки, проверь перемотку и повтор.", "Check com.unity.timeline, build tracks and bindings, verify scrubbing and replay."),
  camera: feature("Cinemachine", "unity-rendering", "Проверь версию Cinemachine, настрой цели и плавные переходы камер, исключи скачки.", "Check Cinemachine version, configure targets and blends and check for jumps."),
  hide: feature("Скрыть HUD при записи", "", "Временно скрой игровой HUD и восстанови исходную видимость после съёмки.", "Hide gameplay HUD temporarily and restore visibility after capture."),
  mp4: feature("Записать MP4", "unity-rendering", "Проверь Recorder, запиши MP4, открой файл, сверь длительность, FPS и первый, средний и последний кадры.", "Check Recorder, capture MP4, reopen and verify duration, FPS and first, middle and last frames."),
  png: feature("Серия PNG", "unity-rendering", "Выведи нумерованные PNG в отдельную папку, проверь число кадров и отсутствие пропусков.", "Output numbered PNGs to a separate folder. Check count and gaps."),
  poseLoop: feature("Зацикливание", "unity-animation", "Проверь стык цикла, положение стоп и скорость в соседних кадрах. Исключи дублирование замыкающего кадра.", "Check loop continuity, foot position and velocity around the seam. Exclude duplicate closing frames."),
  poses: feature("Движение", "unity-animation", "Поставь ключевые позы, настрой тайминг и проверь промежуточные кадры.", "Key the poses, tune timing and inspect in-betweens."),
  rig: feature("Риг", "unity-animation", "Создай или адаптируй скелет под модель. Проверь иерархию костей, позу покоя и деформации в крайних позах.", "Create or adapt a skeleton for the model. Verify bone hierarchy, rest pose and deformation at extreme poses."),
  ik: feature("IK", "unity-animation", "Для персонажа проверь баланс тела и опору стоп. Настрой цели и ограничения IK. Проверь контакты и отсутствие скачков.", "Check character balance and foot planting. Set IK targets and constraints. Test contacts and continuity."),
  root: feature("Root Motion", "unity-animation", "Согласуй перенос корня с контроллером, исключи двойное движение.", "Match root displacement to the controller and prevent double movement."),
  nav: feature("Навигация", "unity-physics-movement", "Проверь пути, узкие проходы и недоступную цель. Ограничь частоту пересчёта.", "Check paths, narrow passages and unreachable targets. Bound repath frequency."),
  combat: feature("Бой", "unity-combat-system", "Настрой дальность, урон и перезарядку. Проверь уход цели и повторное попадание.", "Set reach, damage and cooldown. Check target loss and repeated hits."),
  terrain: feature("Рельеф и растительность", "unity-worldbuilding", "Размести растительность по высоте и уклону, сохрани свободными игровые маршруты.", "Scatter foliage by height and slope while keeping routes clear."),
  console: feature("Консоль и ссылки", "unity-mcp-orchestrator", "Проверь первую ошибку, Missing Scripts и ссылки префабов.", "Inspect the first error, missing scripts and prefab references."),
};

export type Feature = keyof typeof features;
export const groups: Record<string, Feature[]> = {
  "unity-ui": ["visualOnly", "logic", "motion", "audio", "mobile", "pad", "locale", "matrix", "prefab"],
  "unity-code": ["integrate", "demo", "input", "physics", "animator", "fx", "audio", "hud", "progress", "tests", "perf"],
  "unity-video": ["timeline", "camera", "light", "fx", "audio", "hide", "mp4", "png"],
  pipeline: ["uv", "bake", "lod", "collider", "animator", "prefab", "integrate", "logic"],
  lookdev: ["light", "materials", "post", "perf"],
  animation: ["poses","poseLoop", "rig", "animator", "ik", "root", "audio", "input"],
  debug: ["diagnosis", "console", "physics", "perf", "tests"],
  audit: ["overview", "console", "perf", "materials", "physics"],
  game: ["prototype", "physics", "light", "materials", "hud", "audio", "fx", "progress", "combat", "tests", "perf"],
  world: ["layout", "materials", "terrain", "light", "post", "nav", "collider", "lod", "perf"],
  character: ["controls", "rig", "poses", "physics", "animator", "ik", "root", "combat", "audio", "prefab"],
  ai: ["patrol", "nav", "combat", "animator", "audio", "tests", "perf"],
};

const core: Record<string, string[]> = {
  "unity-ui": ["unity-visual-first", "unity-ui-ugui"],
  "unity-code": ["unity-script-architecture", "unity-serialized-data"],
  "unity-video": ["unity-animation"],
  pipeline: ["blender-export-pipelines", "unity-project-structure"],
  game: ["unity-scene-loading", "unity-script-architecture"],
  world: ["unity-worldbuilding", "unity-scene-hierarchy"],
  character: ["unity-physics-movement", "unity-script-architecture"],
  ai: ["unity-script-architecture", "unity-tags-layers"],
};

export const choices: Record<string, [string, string, string][]> = {
  "unity-ui": [
    ["auto", "Стиль проекта", "Project style"], ["aaa", "AAA", "AAA"], ["minimal", "Минимализм", "Minimal"],
    ["sci", "Фантастика", "Sci-fi"], ["fantasy", "Фэнтези", "Fantasy"], ["mobile", "Мобильный", "Mobile"],
    ["pixel", "Пиксельный", "Pixel art"], ["reference", "По референсу", "Match reference"],
  ],
  "unity-code": [
    ["auto", "По задаче", "As requested"], ["code", "Только C#", "C# only"],
    ["components", "Настроить компоненты", "Wire components"], ["refactor", "Рефакторинг без изменения поведения", "Behaviour-preserving refactor"],
  ],
  pipeline: [
    ["new", "Создать модель с нуля", "Create a new model"], ["open", "Открытая модель Blender", "Open Blender model"],
    ["file", "Готовый FBX / GLB", "Existing FBX / GLB"], ["imported", "Ассет в Unity", "Existing Unity asset"],
  ],
  "unity-video": [
    ["cutscene", "Катсцена", "Cutscene"], ["gameplay", "Геймплей", "Gameplay"],
    ["cinematic", "Кинематографический ролик", "Cinematic"], ["orbit", "Облёт объекта", "Object orbit"],
  ],
};

for (const item of specialties) {
  groups[item.id] = item.modules;
  core[item.id] = [item.skill];
  choices[item.id] = item.modes;
}


const blenderSkills: Partial<Record<Feature, string>> = {
  light: "blender-lighting-lookdev", materials: "blender-pbr-materials", post: "blender-compositing",
  prototype: "blender-game-prototype", layout: "blender-environment-kits", overview: "blender-qc-audit", diagnosis: "blender-core",
  poseLoop: "blender-loop-motion", poses: "blender-animation", rig: "blender-character-rigging", ik: "blender-character-rigging", root: "blender-animation",
  audio: "blender-video-editing", perf: "blender-game-optimization", physics: "blender-simulation",
};

export function available(id: string, options: Options) {
  const unityOnly = ["file", "imported"].includes(options.choices.pipeline);
  return (groups[id] ?? []).filter(key => {
    if (id === "unity-ui" && key === "logic" && effectiveKeys(id,options).has("visualOnly")) return false;
    if (multiEngine.includes(id) && options.engine === "blender") return !!blenderSkills[key];
    if (id === "pipeline" && unityOnly) return !["uv", "bake", "lod"].includes(key);
    if (id === "unity-code" && options.choices[id] === "code") return ["tests", "perf"].includes(key);
    return true;
  });
}

export function selected(id: string, options: Options) {
  const keys = effectiveKeys(id,options);
  return available(id, options).filter(key => keys.has(key) &&
    (options.save || (key !== "mp4" && key !== "png")));
}

export function skillsFor(id: string, options: Options) {
  const custom = [...options.extraSkills.split(/[,\s]+/), ...options.modules["skills:" + id] ?? []]
    .filter(name => /^[\w-]+$/.test(name));
  const suggested = recommendations(id, options, selected(id, options));
  if (!groups[id]) return [...new Set([...suggested.keys(), ...custom])];
  const blender = (multiEngine.includes(id) && options.engine === "blender") ||
    specialties.some(item => item.id === id && item.area === "blender");
  const auto = multiEngine.includes(id) && (options.engine === "both" || (options.engine === "auto" && !variants[id]));
  const variant = variants[id];
  const skills: (string | undefined)[] = selected(id, options).map(key => blender ? blenderSkills[key] ?? features[key].skill : features[key].skill);
  if (auto) skills.push("blender-mcp", ...selected(id, options).map(key => key === "prototype" ? undefined : blenderSkills[key]));
  skills.push(...suggested.keys());
  if (variant && (blender || auto) && !(id === "game" && auto)) skills.push(variant[0]);
  if (options.engine === "both" && variant) skills.push("blender-to-unity");
  if (id === "animation") {
    if (options.engine === "both") skills.push("blender-to-unity");
    if (blender || auto) skills.push("blender-animation");
    if (!blender) skills.push("unity-animation");
  }
  if (id === "pipeline" && ["file", "imported"].includes(options.choices.pipeline)) skills.push("unity-project-structure");
  else if (!blender || !variant) skills.push(...core[id] ?? []);
  return [...new Set([blender ? "blender-mcp" : "unity-mcp-orchestrator", ...skills,
    ...custom].filter((skill): skill is string => !!skill && (!multiEngine.includes(id) ||
      (options.engine !== "blender" || !skill.startsWith("unity-")) &&
      (options.engine !== "unity" || !skill.startsWith("blender-")))))];
}

export function moduleSections(id: string, options: Options): Section[] {
  if (!groups[id]) {
    const extra = skillsFor(id, options).join(", ");
    return extra ? [s("ДОПОЛНИТЕЛЬНЫЕ СКИЛЛЫ", "EXTRA SKILLS",
      "Прочитай доступные через python3 mcp.py skill <name>. Если скилл отсутствует, продолжай штатными средствами. " + extra,
      "Read available entries via python3 mcp.py skill <name>. Fall back to built-in tools for missing skills. " + extra)] : [];
  }
  const keys = selected(id, options);
  const skills = skillsFor(id, options).join(", ");
  const audit = id === "audit";
  const modes = choices[id];
  const chosen = picked(id,options).map(p=>p.choice).filter(Boolean);
  const combined = allowsMultiple(id) && id !== "unity-ui";
  const activeModes = modes?.filter(([key])=>combined ? chosen.includes(key) : key === options.choices[id]) ?? [];
  if (!activeModes.length && modes?.length && !combined) activeModes.push(modes[0]);
  const mode = activeModes.length > 0;
  const uiScope = id === "unity-ui" && keys.includes("visualOnly");
  const fullScreen = id === "unity-ui" && ["logic", "motion", "matrix", "prefab"].every(k => keys.some(key=>key===k));
  const editor = multiEngine.includes(id) && ["unity", "blender"].includes(options.engine) ? options.engine : "";
  const shot = id === "unity-video" ? [(options.duration || 10) + " s", options.fps + " fps", options.resolution].join(" · ") : "";
  const summary = (index: 1 | 2) => [activeModes.map(row=>row[index]).join(" + "), editor, shot, id === "pipeline" && options.choices.platform].filter(Boolean).join(" · ");
  const auditLabels: Partial<Record<Feature, string>> = {
    overview: "General overview", console: "Console and missing references", perf: "Performance", materials: "Materials", physics: "Physics",
  };
  const blenderText: Partial<Record<Feature, [string,string]>> = {
    perf: ["Сравни плотность сетки и скорость просмотра до и после.", "Compare mesh density and viewport performance before and after."],
    root: ["Проверь траекторию корневой кости.", "Verify the root bone trajectory."],
    audio: ["Проверь синхронизацию звука на таймлайне.", "Check audio sync on the timeline."],
    physics: ["Проверь коллизии и физику в сцене.", "Check collisions and physics in the scene."],
  };
  const lines = (lang: "ru" | "en") => keys.filter(k=>k !== "visualOnly").map(k =>
    "- " + (audit ? (lang === "ru" ? features[k].label : auditLabels[k]) : (editor === "blender" && blenderText[k]?.[lang === "ru" ? 0 : 1]) || features[k][lang])).join("\n");
  return [s("МОДУЛИ И СКИЛЛЫ", "MODULES AND SKILLS",
    (mode || shot ? "Выбранный режим: " : "") + summary(1) + (fullScreen ? "\nСобери готовый экран, подключи действия и проверь весь сценарий. При доработке используй существующий экран." : "") + (uiScope ? "\nТолько оформление. Сохрани существующие действия и привязки, не добавляй игровую логику." : "") + (editor ? " — работай только в этом редакторе, пропускай указания для другого." : "") + "\n" + (audit ? "Только чтение. Проверь выбранные области в первую очередь." : freedom(id,options) ? "Сохрани выбранный результат, самостоятельно подбери методы." : "Выполни базовую задачу и выбранные дополнения. Остальное добавляй только по явной задаче.") +
    (!options.save && keys.includes("progress") ? "\nПроверяй сохранение и загрузку в памяти, не записывай файлы." : "") + (activeModes.length > 1 ? "\nВыполни все отмеченные варианты вместе. Для разных объектов или сцен создай отдельные варианты и проверь каждый." : "") + "\n" + lines("ru") + "\nПроверь список через python3 mcp.py skills (v6.3 также поддерживает check-skills <имена>). Загрузи применимые через python3 mcp.py skill <name>: " + skills +
    ". Учитывай редактор и версию. Если скилл или пакет недоступен, используй доступный аналог, отметь ограничения. Не устанавливай пакеты без явного задания.",
    (mode || shot ? "Selected mode: " : "") + summary(2) + (fullScreen ? "\nBuild a complete screen, wire actions and test the full flow. Reuse an existing screen for updates." : "") + (uiScope ? "\nVisual design only. Preserve existing actions and bindings, do not add gameplay logic." : "") + (editor ? " — work only in this editor and skip instructions for the other." : "") + "\n" + (audit ? "Read only. Prioritise selected areas." : freedom(id,options) ? "Preserve the selected outcome and choose methods independently." : "Complete the base task and selected extras. Only add other work if explicitly requested.") +
    (!options.save && keys.includes("progress") ? "\nTest saving and loading in memory without writing files." : "") + (activeModes.length > 1 ? "\nDeliver all selected modes together. For distinct objects or scenes create and check each variant separately." : "") + "\n" + lines("en") + "\nCheck python3 mcp.py skills (v6.3 also supports check-skills <names>) and load relevant entries via python3 mcp.py skill <name>: " + skills +
    ". Match editor and version. If unavailable, use an available alternative and report limits. Install packages only if explicitly requested.")];
}

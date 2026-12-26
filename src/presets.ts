import { specialties } from "./prompts/specialties";
import type { Options } from "./prompts/profiles";
import type { Feature } from "./prompts/modules";

export type Preset = {
  title: string;
  detail: string;
  modules: Feature[];
  choice?: string;
};

function result(title: string, detail: string, modules: Feature[] = [], choice?: string): Preset {
  return { title, detail, modules, choice };
}

export const presets: Record<string, Preset[]> = {
  "unity-ui": [
    result("С нуля под ключ", "Рабочие кнопки, переходы и проверка размеров", ["logic", "motion", "matrix", "prefab"]),
    result("Только оформление", "Цвета, шрифты и расположение элементов", ["visualOnly"]),
    result("Оживить анимацией", "Плавные переходы и реакции на нажатия", ["motion"]),
    result("Для телефона", "Касания и отступы от краёв экрана", ["logic", "mobile", "motion"]),
    result("Разные экраны", "Проверка на узких и широких мониторах", ["matrix"]),
    result("Для геймпада", "Фокус, выбор и возврат без мыши", ["logic", "pad"]),
  ],
  "unity-code": [
    result("Только код", "Скрипты без изменений сцены", [], "code"),
    result("Встроить в игру", "Компоненты и связи в текущей сцене", ["integrate", "tests"], "components"),
    result("Сделать демо", "Отдельная сцена с управлением", ["demo", "input"], "auto"),
  ],
  "unity-video": [
    result("Катсцена", "Постановка внутри игры", ["timeline", "camera"], "cutscene"),
    result("Запись игры", "Сохранить игровой процесс в MP4", ["mp4"], "gameplay"),
    result("Облёт модели", "Движение камеры вокруг объекта", ["camera", "light"], "orbit"),
  ],
  pipeline: [
    result("С нуля", "Создать модель и перенести в игру", ["prefab"], "new"),
    result("Из Blender", "Взять открытую модель", ["bake", "prefab"], "open"),
    result("Из файла", "Импортировать FBX или GLB", ["prefab", "integrate"], "file"),
  ],
  game: [
    result("Прототип", "Один уровень и игровой цикл", ["prototype"]),
    result("С прогрессом", "Показатели на экране и сохранение", ["hud", "progress"]),
    result("С боем", "Атаки, звук и эффекты", ["combat", "audio", "fx", "hud"]),
  ],
  world: [
    result("План уровня", "Маршруты и ориентиры", ["layout"]),
    result("Ландшафт", "Рельеф, растения и свет", ["terrain", "light"]),
    result("Для игры", "Проходимость и столкновения", ["nav", "collider", "perf"]),
  ],
  ai: [
    result("Патруль", "Наблюдение и поиск цели", ["patrol"]),
    result("Погоня", "Навигация в обход препятствий", ["nav", "animator"]),
    result("Противник", "Преследование, бой и звуки", ["nav", "combat", "audio", "animator"]),
  ],
  character: [
    result("Управление", "Движение и камера", ["controls"]),
    result("Анимация", "Переходы и контакт ног с землёй", ["animator", "ik"]),
    result("Боевой герой", "Физика, атаки и реакции", ["physics", "combat", "animator"]),
  ],
  lookdev: [
    result("Свет", "Тени и отражения", ["light"]),
    result("Поверхности", "Текстуры и материалы", ["materials"]),
    result("Весь кадр", "Свет, материалы и цвет", ["light", "materials", "post"]),
  ],
  animation: [
    result("Движение", "Ключевые позы и плавность", ["poses"]),
    result("Скелет", "Кости и деформация", ["rig"]),
    result("Персонаж", "Контакт с опорой и движение тела", ["ik", "root"]),
  ],
  audit: [
    result("Общий обзор", "Найти главные проблемы", ["overview"]),
    result("Внешний вид", "Сосредоточиться на материалах", ["materials"]),
    result("Скорость", "Проверить производительность", ["perf"]),
  ],
  debug: [
    result("По описанию", "Найти и устранить причину", ["diagnosis"]),
    result("Столкновения", "Проверить поведение физики", ["physics"]),
    result("Зависания", "Проверить нагрузку", ["perf"]),
  ],
  inventory: [
    result("По ячейкам", "Одинаковые вещи складываются вместе", [], "0"),
    result("По весу", "Лимит переносимого груза", [], "1"),
    result("Как в рюкзаке", "Вещи занимают разное место", [], "2"),
  ],
  "combat-system": [
    result("Ближний бой", "Серии ударов и блок", ["combo", "guard"], "0"),
    result("Стрельба", "Выстрелы и попадания", ["fx"], "1"),
    result("Смешанный", "Два вида атак", ["animator", "fx"], "2"),
  ],
  vehicle: [
    result("Аркада", "Лёгкое управление", [], "0"),
    result("Симулятор", "Физика подвески и сцепления", ["suspension"], "1"),
    result("Баланс", "Подвеска и камера погони", ["suspension", "chase"], "2"),
  ],
  quests: [
    result("Один путь", "Последовательность событий", [], "0"),
    result("С выбором", "Ответы влияют на финал", ["branches"], "1"),
    result("Цепочка", "Прогресс и награды", ["progress", "rewards"], "2"),
  ],
  optimization: [
    result("Только анализ", "Без изменений проекта", [], "0"),
    result("Исправить", "Устранить главное узкое место", ["perf"], "1"),
    result("Полный разбор", "Память, графика и время кадра", ["memory", "batches", "perf"], "2"),
  ],
  vfx: [
    result("Вспышка", "Разовый эффект", [], "0"),
    result("Постоянный", "Повторять без разрыва", [], "1"),
    result("Шлейф", "След за объектом", ["trails"], "2"),
  ],
  architecture: [
    result("Интерьер", "Комната и мебель", ["furniture"], "0"),
    result("Экстерьер", "Фасад при дневном свете", ["daylight"], "1"),
    result("Планировка", "Габариты и проходы", [], "2"),
  ],
  product: [
    result("Каталог", "Серия ракурсов", ["angles"], "0"),
    result("Реклама", "Выразительный свет и цвет", ["materials", "post"], "1"),
    result("Макро", "Фактура крупным планом", ["materials"], "2"),
  ],
};

for (const profile of specialties) {
  presets[profile.id] ??= profile.modes.map(([choice, name]) => result(name, profile.tagline.ru, [], choice));
}

const blenderPresets: Record<string, Preset[]> = {
  game: [result("Прототип", "Игровой цикл во вьюпорте", ["prototype"]), result("Физика", "Контакты и столкновения", ["physics"]), result("С оформлением", "Материалы и свет", ["materials","light"])],
  world: [result("План уровня", "Маршруты и ориентиры", ["layout"]), result("Освещение", "Свет и тени", ["light"]), result("Детализация", "Материалы и плотность сетки", ["materials","perf"])],
  character: [result("Скелет", "Кости и веса", ["rig"]), result("Позы", "Ключи и контакты", ["poses","ik"]), result("В движении", "Скелет, позы и перемещение", ["rig","poses","root"])],
  vehicle: [result("Аркада", "Упрощённое движение", ["rig"],"0"), result("Симуляция", "Механика колёс и подвески", ["rig","perf"],"1"), result("Гибрид", "Механика и материалы", ["rig","materials"],"2")],
  vfx: [result("Импульс", "Вспышка", ["light"],"0"), result("Цикл", "Бесшовное повторение", [],"1"), result("След", "Материал шлейфа", ["materials"],"2")],
};
export function presetList(id: string, options: Options) {
  return options.engine === "blender" && blenderPresets[id] ? blenderPresets[id] : presets[id];
}


const combinable = new Set([
  "game","world","ai","character","lookdev","animation","audit","debug","unity-ui",
  "architecture","product","face","sound","locale","atlas","webgame","terrain",
  "escape","loop","boards","exploded","cables","slices","tiles","city","weather",
  "jewels","clothlab","navmesh","ink","paper","inventory","quests","vfx",
]);

export function allowsMultiple(id: string) {
  return combinable.has(id);
}

// Keep result selections separate from manual modules and from other editor variants.
function bucket(id: string, o: Options) {
  return "results:" + id + (o.engine === "blender" && blenderPresets[id] ? ":blender" : "");
}
const token = (p: Preset) => p.choice ?? p.modules.join("+");

export function picked(id: string, o: Options): Preset[] {
  const saved = o.modules[bucket(id,o)];
  const items = presetList(id,o) ?? [];
  if (saved) return items.filter(p => saved.includes(token(p)) && (allowsMultiple(id) || p.choice === o.choices[id]));
  // Legacy saves may contain only the mode value. Never infer a package from manually added keys.
  const choice = o.choices[id];
  return choice != null ? items.filter(p=>p.choice === choice) : [];
}

export function effectiveKeys(id: string, o: Options) {
  return new Set([...(o.modules[id] ?? []), ...picked(id,o).flatMap(p=>p.modules)]);
}

function storePicks(id: string, o: Options, next: Preset[], manual = o.modules[id] ?? []): Options {
  const choices = {...o.choices};
  if (!allowsMultiple(id) && next[0]?.choice) choices[id] = next[0].choice;
  if (allowsMultiple(id) && id !== "unity-ui") delete choices[id];
  return {...o, choices, modules: {...o.modules, [id]:manual, [bucket(id,o)]:next.map(token)}};
}

function conflict(id: string, p: Preset, other: Preset) {
  if (id === "unity-ui") {
    const incompatible = (item: Preset) => item.modules.includes("logic");
    return (p.modules.includes("visualOnly") && incompatible(other)) ||
      (other.modules.includes("visualOnly") && incompatible(p));
  }
  return id === "quests" && ((p.choice === "0" && other.choice === "1") || (p.choice === "1" && other.choice === "0"));
}

export function applyPreset(id: string, item: Preset, o: Options): Options {
  const active = picked(id,o);
  if (!allowsMultiple(id)) return storePicks(id,o,[item]);
  if (active.includes(item)) return storePicks(id,o,active.filter(p=>p!==item));
  const next = active.filter(p=>!conflict(id,item,p));
  const manual = (o.modules[id] ?? []).filter(k=>!(id==="unity-ui" && k==="visualOnly" && item.modules.includes("logic")));
  return storePicks(id,o,[...next,item],manual);
}

export function changeMode(id:string, value:string, o:Options) {
  if (id === "unity-ui") return {...o,choices:{...o.choices,[id]:value}};
  const match = presetList(id,o)?.find(p=>p.choice===value);
  return storePicks(id,{...o,choices:{...o.choices,[id]:value}},match?[match]:[]);
}

export function toggleModule(id:string, key:Feature, o:Options): Options {
  const shortcut = presetList(id,o)?.find(p=>p.modules.length===1 && p.modules[0]===key && !p.choice);
  if (shortcut && allowsMultiple(id) && !effectiveKeys(id,o).has(key)) return applyPreset(id,shortcut,o);
  const manual = new Set(o.modules[id] ?? []);
  const current = picked(id,o);
  const remove = effectiveKeys(id,o).has(key);
  const next = current.filter(p => !p.modules.includes(key));
  // Customising a package retains its other features, without pinning shared dependencies.
  const held = new Set(next.flatMap(p=>p.modules));
  for (const p of current) if (!next.includes(p)) {
    for (const feature of p.modules) if (!held.has(feature) && feature!=="visualOnly") manual.add(feature);
  }
  if (remove) manual.delete(key); else manual.add(key);
  return storePicks(id,o,next,[...manual]);
}

// Recognise exact legacy packages once. Leave ambiguous custom mixes untouched.
export function migrateResults(o: Options): Options {
  let next = o;
  for (const id of Object.keys(presets)) {
    if (o.modules[bucket(id,o)] || !o.modules[id]) continue;
    const keys = o.modules[id];
    const items = presetList(id,o);
    const exact = items.find(p => (!p.choice || p.choice === o.choices[id]) &&
      p.modules.length === keys.length && p.modules.every(k=>keys.includes(k)));
    if (exact) next = storePicks(id,next,[exact],[]);
    else if (!keys.length && ["game","world","character","ai","audit","debug","unity-ui"].includes(id)) {
      const base = id === "unity-ui" ? items[1] : items[0];
      if (base && !base.choice && !(id==="character" && o.engine==="blender")) next=storePicks(id,next,[base],[]);
    } else if (id==="animation") {
      const full = items.filter(p=>p.modules.every(k=>keys.includes(k)));
      next=storePicks(id,next,full,keys.filter(k=>!full.some(p=>p.modules.some(m=>m===k))));
    }
  }
  return next;
}

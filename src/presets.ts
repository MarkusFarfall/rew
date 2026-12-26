import { specialties } from "./prompts/specialties";
import type { Options } from "./prompts/profiles";
import { choices, type Feature } from "./prompts/modules";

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
    result("Только оформление", "Цвета, шрифты и расположение элементов"),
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
    result("Прототип", "Один уровень и игровой цикл"),
    result("С прогрессом", "Показатели на экране и сохранение", ["hud", "progress"]),
    result("С боем", "Атаки, звук и эффекты", ["combat", "audio", "fx", "hud"]),
  ],
  world: [
    result("План уровня", "Маршруты и ориентиры"),
    result("Ландшафт", "Рельеф, растения и свет", ["terrain", "light"]),
    result("Для игры", "Проходимость и столкновения", ["nav", "collider", "perf"]),
  ],
  ai: [
    result("Патруль", "Наблюдение и поиск цели"),
    result("Погоня", "Навигация в обход препятствий", ["nav", "animator"]),
    result("Противник", "Преследование, бой и звуки", ["nav", "combat", "audio", "animator"]),
  ],
  character: [
    result("Управление", "Движение и камера"),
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
    result("Общий обзор", "Найти главные проблемы"),
    result("Внешний вид", "Сосредоточиться на материалах", ["materials"]),
    result("Скорость", "Проверить производительность", ["perf"]),
  ],
  debug: [
    result("По описанию", "Найти и устранить причину"),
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
  game: [result("Прототип", "Игровой цикл во вьюпорте"), result("Физика", "Контакты и столкновения", ["physics"]), result("С оформлением", "Материалы и свет", ["materials","light"])],
  world: [result("План уровня", "Маршруты и ориентиры"), result("Освещение", "Свет и тени", ["light"]), result("Детализация", "Материалы и плотность сетки", ["materials","perf"])],
  character: [result("Скелет", "Кости и веса", ["rig"]), result("Позы", "Ключи и контакты", ["poses","ik"]), result("В движении", "Скелет, позы и перемещение", ["rig","poses","root"])],
  vehicle: [result("Аркада", "Упрощённое движение", ["rig"],"0"), result("Симуляция", "Механика колёс и подвески", ["rig","perf"],"1"), result("Гибрид", "Механика и материалы", ["rig","materials"],"2")],
  vfx: [result("Импульс", "Вспышка", ["light"],"0"), result("Цикл", "Бесшовное повторение", [],"1"), result("След", "Материал шлейфа", ["materials"],"2")],
};
export function presetList(id: string, options: Options) {
  return options.engine === "blender" && blenderPresets[id] ? blenderPresets[id] : presets[id];
}

export function currentPreset(id: string, options: Options) {
  const keys = options.modules[id] ?? [];
  if (id === "unity-ui" && !options.modules[id]) return undefined;
  return presetList(id, options)?.find(item =>
    (!item.choice || item.choice === (options.choices[id] ?? choices[id]?.[0][0])) &&
    item.modules.length === keys.length && item.modules.every(key => keys.includes(key)));
}

export function applyPreset(id: string, item: Preset, options: Options): Options {
  if (id === "animation") {
    const keys = options.modules[id] ?? [];
    const next = item.modules.every(k => keys.includes(k)) ? keys.filter(k => !item.modules.some(key => key === k)) : [...new Set([...keys, ...item.modules])];
    return { ...options, modules: { ...options.modules, [id]: next } };
  }
  return {
    ...options,
    choices: item.choice ? { ...options.choices, [id]: item.choice } : options.choices,
    modules: { ...options.modules, [id]: item.modules },
  };
}

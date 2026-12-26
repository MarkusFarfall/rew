import type { Feature } from "./modules";

type Specialty = {
  id: string;
  icon: string;
  area: "unity" | "blender";
  name: { ru: string; en: string };
  tagline: { ru: string; en: string };
  example: { ru: string; en: string };
  keywords: string[];
  brief: { ru: string; en: string };
  skill: string;
  modules: Feature[];
  modes: [string, string, string][];
};

export const specialties: Specialty[] = [
  {
    id: "inventory",
    icon: "🎒",
    area: "unity",
    name: {"ru":"Инвентарь и крафт","en":"Inventory and crafting"},
    tagline: {"ru":"Слоты, предметы, рецепты и обмен","en":"Slots, items, recipes and exchange"},
    example: {"ru":"Сделай рюкзак на 24 слота с крафтом","en":"Build a 24-slot backpack with crafting"},
    keywords: ["инвентар","крафт","inventory","crafting","рюкзак"],
    brief: {"ru":"Отдели описание предмета от экземпляра. Проверь вместимость до списания ресурсов, при отмене верни всё исходное состояние. Проверь полный рюкзак, разделение стека и повторную загрузку.","en":"Separate immutable definitions from item instances. Validate capacity before consuming ingredients and restore the whole state on cancellation. Test a full bag, stack splits and reload."},
    skill: "unity-inventory",
    modules: ["recipes","trade","hud","progress","audio","tests"],
    modes: [["0","Стеки","Stacks"],["1","Вес","Weight"],["2","Сетка","Grid"]],
  },
  {
    id: "combat-system",
    icon: "⚔️",
    area: "unity",
    name: {"ru":"Боевая система","en":"Combat system"},
    tagline: {"ru":"Урон, окна попаданий и реакции","en":"Damage, hit windows and reactions"},
    example: {"ru":"Реализуй комбо из трёх атак с блоком","en":"Build a three-hit combo with blocking"},
    keywords: ["комбо","боевая","ближний бой","combat","hitbox"],
    brief: {"ru":"Раздели подготовку, активную фазу и восстановление. Учитывай одну цель один раз за удар. Проверь отмену, смерть, паузу и повторное попадание.","en":"Separate windup, active and recovery phases. Count each target once per strike. Test cancellation, death, pause and repeat hits."},
    skill: "unity-combat-system",
    modules: ["combo","guard","animator","fx","audio","hud","tests"],
    modes: [["0","Ближний бой","Melee"],["1","Дальний бой","Ranged"],["2","Смешанный","Mixed"]],
  },
  {
    id: "vehicle",
    icon: "🚗",
    area: "unity",
    name: {"ru":"Транспорт","en":"Vehicle controller"},
    tagline: {"ru":"Подвеска, управление и сцепление","en":"Suspension, steering and traction"},
    example: {"ru":"Настрой багги для езды по грунту","en":"Tune an off-road buggy"},
    keywords: ["машин","автомоб","багги","транспорт","vehicle","racing"],
    brief: {"ru":"Сверь размеры колёс и массу. Настрой ускорение, торможение и зависимость руления от скорости. Проверь прямую, склон, разворот и восстановление после переворота.","en":"Match wheel size and mass. Tune acceleration, braking and speed-sensitive steering. Test straight travel, slope, U-turn and rollover recovery."},
    skill: "unity-vehicle",
    modules: ["suspension","chase","input","audio","hud","prefab","perf"],
    modes: [["0","Аркада","Arcade"],["1","Симуляция","Simulation"],["2","Гибрид","Hybrid"]],
  },
  {
    id: "quests",
    icon: "🧭",
    area: "unity",
    name: {"ru":"Квесты и диалоги","en":"Quests and dialogue"},
    tagline: {"ru":"Ветвления, условия и награды","en":"Branches, conditions and rewards"},
    example: {"ru":"Собери диалог с двумя концовками и наградой","en":"Create a branching dialogue with two endings and a reward"},
    keywords: ["квест","диалог","quest","dialogue"],
    brief: {"ru":"Задай устойчивые ID узлов и явные условия. Проверь достижимость концовок, выход из диалога и однократную выдачу награды.","en":"Use stable node IDs and explicit conditions. Verify reachable endings, dialogue exit and one-time rewards."},
    skill: "unity-quests",
    modules: ["branches","rewards","locale","progress","hud","audio","tests"],
    modes: [["0","Линейный","Linear"],["1","Ветвление","Branching"],["2","Цепочка","Quest chain"]],
  },
  {
    id: "optimization",
    icon: "⚡",
    area: "unity",
    name: {"ru":"Оптимизация Unity","en":"Unity optimization"},
    tagline: {"ru":"Замеры времени кадра и памяти","en":"Frame time and memory measurements"},
    example: {"ru":"Найди причину просадок FPS при спавне врагов","en":"Investigate frame drops when enemies spawn"},
    keywords: ["оптимиз","optimi","просад","профилир","gc alloc"],
    brief: {"ru":"Зафиксируй устройство, сцену и нагрузку. Раздели CPU, GPU и GC. В режиме анализа только измеряй. После правок повтори замер на том же маршруте. Отделяй гипотезы от измерений.","en":"Record device, scene and workload. Separate CPU, GPU and GC costs. Measure only in analysis mode. Repeat the same route after changes. Distinguish hypotheses from measurements."},
    skill: "unity-optimization",
    modules: ["memory","batches","perf","console"],
    modes: [["0","Анализ","Analysis only"],["1","Точечная правка","Targeted fix"],["2","Полный проход","Full pass"]],
  },
  {
    id: "vfx",
    icon: "✨",
    area: "unity",
    name: {"ru":"Эффекты Unity","en":"Unity VFX"},
    tagline: {"ru":"Частицы, шейдеры и эффекты попаданий","en":"Particles, shaders and impact effects"},
    example: {"ru":"Сделай эффект искр при ударе о металл","en":"Make sparks for a metal impact"},
    keywords: ["vfx","частиц","искр","particle","эффект удар"],
    brief: {"ru":"Согласуй эффект с рендер-пайплайном. Раздели силуэт, яркое ядро и затухание. Проверь на светлом и тёмном фоне и при повторном запуске.","en":"Match the render pipeline. Separate silhouette, bright core and decay. Check bright and dark backgrounds and retriggering."},
    skill: "unity-vfx",
    modules: ["pool","trails","audio","prefab","perf"],
    modes: [["0","Импульс","Burst"],["1","Цикл","Loop"],["2","След","Trail"]],
  },
  {
    id: "architecture",
    icon: "🏠",
    area: "blender",
    name: {"ru":"Архитектурная визуализация","en":"Architectural visualization"},
    tagline: {"ru":"Планировка, масштаб и интерьер","en":"Layout, dimensions and interior"},
    example: {"ru":"Собери кухню 4×3 метра с островом","en":"Build a 4×3 metre kitchen with an island"},
    keywords: ["архвиз","кухн","квартир","archviz","interior design"],
    brief: {"ru":"Построй оболочку в метрах, проверь толщину стен, проёмы и зоны открывания дверей. Сверь габариты сверху и перспективу с уровня глаз.","en":"Build in metres, check wall thickness, openings and door swing clearances. Verify dimensions from above and perspective at eye level."},
    skill: "blender-architecture",
    modules: ["furniture","daylight","materials","light","post"],
    modes: [["0","Интерьер","Interior"],["1","Экстерьер","Exterior"],["2","Планировка","Floor plan"]],
  },
  {
    id: "product",
    icon: "📷",
    area: "blender",
    name: {"ru":"Предметная съёмка","en":"Product photography"},
    tagline: {"ru":"Студийный свет и серия кадров","en":"Studio lighting and shot sets"},
    example: {"ru":"Сними флакон духов на тёмном фоне","en":"Photograph a perfume bottle against a dark background"},
    keywords: ["предметн","каталож","флакон","product shot","packshot"],
    brief: {"ru":"Сохрани геометрию исходного товара. Проверь контур, отражения и читаемость этикетки. Сделай один основной кадр, сравни края и мелкие детали при масштабе 100%.","en":"Preserve original product geometry. Check outline, reflections and label legibility. Produce a hero still and inspect edges and fine detail at 100%."},
    skill: "blender-product",
    modules: ["angles","alpha","daylight","materials","post"],
    modes: [["0","Каталог","Catalogue"],["1","Рекламный кадр","Hero shot"],["2","Макро","Macro"]],
  },
];

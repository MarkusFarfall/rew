import {s} from "./shared";
import type {Options} from "./profiles";

export function freedom(id: string, o: Options) {
  const value = o.choices["freedom:" + id];
  return value === "free" || value === "strict" ? value : "balanced";
}

export function direction(id: string, o: Options) {
  const level = freedom(id,o);
  const ru = level === "free"
    ? "Сам выбери лучший способ достичь результата. Считай рецепты профиля и список скиллов рекомендациями. Меняй порядок, заменяй неудачные подходы и выбирай любые подходящие доступные скиллы, включая отсутствующие в списке. Проверь результат и кратко объясни важные решения."
    : level === "strict" ? "Следуй выбранным шагам и модулям. Не расширяй задачу. Если инструмент недоступен, используй ближайший совместимый и отметь замену."
    : "Следуй плану профиля. Сам заполни пробелы, выбери подходящие скиллы и адаптируй реализацию к проекту.";
  const en = level === "free"
    ? "Choose the best method for the outcome. Treat workflow recipes and skill lists as suggestions. Reorder steps, replace ineffective approaches and choose any relevant available skills, including unlisted ones. Verify the result and explain important decisions briefly."
    : level === "strict" ? "Follow selected steps and modules. Keep scope fixed. If a tool is unavailable, use the closest compatible fallback and report it."
    : "Follow the profile plan. Fill gaps independently, choose suitable skills and adapt implementation to the project.";
  return s("СВОБОДА ДЕЙСТВИЙ", "CREATIVE CONTROL",
    ru + " Заверши за один сеанс. Соблюдай явные требования, выбранный редактор, ограничения на запись, оплату и установку. Сохрани режим только чтения, если он задан.",
    en + " Finish in one session. Respect explicit requirements, editor choice, file, payment and installation permissions. Preserve read-only mode when set.");
}

type Field = [string,string,string,string[]];
export const gameFields: Field[] = [
  ["dimension","Формат","Format",["2D","2.5D","3D"]],
  ["genre","Жанр","Genre",["Платформер|Platformer","Головоломка|Puzzle","Экшен|Action","Гонки|Racing","Стратегия|Strategy","Рогалик|Roguelike","Выживание|Survival","Приключение|Adventure"]],
  ["camera","Камера","Camera",["Сбоку|Side view","Сверху|Top down","Изометрия|Isometric","От первого лица|First person","От третьего лица|Third person"]],
  ["art","Стиль","Art direction",["Пиксельный|Pixel art","Рисованный|Hand drawn","Мультяшный|Cartoon","Low poly","Реализм|Realistic","Минимализм|Minimalist"]],
  ["controls","Управление","Input",["Клавиатура|Keyboard","Клавиатура и мышь|Keyboard and mouse","Геймпад|Gamepad","Сенсорное|Touch"]],
  ["goal","Цель игрока","Objective",["Собрать предметы|Collect items","Дойти до финиша|Reach the finish","Выжить по таймеру|Survive a timer","Победить босса|Defeat the boss","Решить загадку|Solve a puzzle"]],
  ["target","Платформа","Target",["ПК|Desktop","WebGL","Android","iOS"]]
];
export function gameValues([key,,,values]: Field, o: Options) {
  if (key === "camera" && ["2D","2.5D"].includes(o.choices["game:dimension"])) return values.slice(0,3);
  if (o.engine === "blender") {
    if (key === "target") return [];
    if (key === "controls") return values.slice(0,2);
  }
  return values;
}
export function gamePlan(o: Options) {
  function body(en: boolean) {
    const lines: string[] = [];
    for (const field of gameFields) {
      const v = o.choices["game:"+field[0]];
      if (gameValues(field,o).includes(v)) lines.push(field[en?2:1]+": "+(v.split("|")[en?1:0] ?? v));
    }
    const dim = o.choices["game:dimension"];
    if (dim === "2D") lines.push(en ? "Use a flat play plane, orthographic camera and 2D collision checks." : "Игровая плоскость, ортографическая камера и проверка столкновений в двух измерениях.");
    if (dim === "2.5D") lines.push(en ? "Use 3D scenery with gameplay constrained to a plane. Check depth and occlusion." : "Объёмные декорации, движение в плоскости. Проверь глубину и перекрытие героя.");
    if (dim === "3D") lines.push(en ? "Check world scale, spatial collisions, camera clipping and traversal." : "Проверь масштаб мира, объёмные коллизии, проходы и пересечения камеры.");
    if (o.engine === "blender" && dim === "2D") lines.push(en ? "Use a fixed viewport and planar hit tests in the modal operator." : "В модальном операторе зафиксируй вид и проверяй контакты на плоскости.");
    if (o.engine === "both" && dim === "2D") lines.push(en ? "Prepare sprites or orthographic renders in Blender and assemble the 2D game in Unity." : "В Blender подготовь спрайты или ортографические рендеры для сборки 2D-игры в Unity.");
    if (!lines.length) return "";
    if (o.engine !== "blender") {
      if (dim === "2D") lines.push(en ? "In Unity use the 2D physics stack for contacts and triggers. Check sprite sorting and scale." : "В Unity используй 2D-физику для контактов и триггеров. Проверь порядок спрайтов и масштаб.");
      if (dim === "2.5D") lines.push(en ? "Lock the unused axis and keep one physics system for interacting objects." : "Ограничь лишнюю ось и используй одну систему физики для взаимодействующих объектов.");
      if (o.choices["game:target"] === "WebGL") lines.push(en ? "Check browser input focus, canvas scaling and initial load." : "Проверь захват ввода в браузере, масштаб холста и первую загрузку.");
      if (["Android","iOS"].includes(o.choices["game:target"])) lines.push(en ? "Respect safe areas. Provide touch controls unless another input was specified. Test two screen ratios." : "Учти безопасные зоны экрана. Если ввод не задан, добавь сенсорное управление. Проверь два соотношения сторон.");
    }
    lines.push(en ? "These choices take precedence over profile defaults. Infer unspecified details from the task. Test the objective and controls. Do not claim untested platform support." : "Эти параметры приоритетнее шаблона профиля. Остальное определи по задаче. Проверь цель и ввод. Не заявляй поддержку платформы без проверки.");
    return lines.join("\n");
  }
  return body(false) ? s("ПАРАМЕТРЫ ИГРЫ","GAME DESIGN",body(false),body(true)) : null;
}

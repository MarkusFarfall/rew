import routes from "./routes.json";
import { DEFAULT_KIT_URL, KIT_SHA256, executionStart } from "./prompts/build";
export type TaskSource = { id: string; rev: number; title: string };
export type Settings = {
  engine: "auto" | "blender" | "unity" | "both";
  mode: "auto" | "create" | "edit" | "audit";
  quality: "quick" | "standard" | "maximum";
  freedom: "strict" | "balanced" | "creative";
  save: boolean;
  history: boolean;
  backup: boolean;
  paid: boolean;
  web: boolean;
};
export const initial: Settings = {
  engine: "auto",
  mode: "auto",
  quality: "standard",
  freedom: "balanced",
  save: true,
  history: true,
  backup: true,
  paid: false,
  web: false,
};
const rules = routes.map((r) => ({
  ...r,
  match: new RegExp(r.pattern.replace(/^мир\|/, "(?:^|[^а-я])мир|"), "iu"),
}));
export function route(task: string, o: Settings) {
  const text = task
    .toLowerCase()
    .replace(/ё/g, "е")
    .split(/чтобы потом|в будущем|позже можно|later i/)[0];
  const b = /блендер|blender/.test(text),
    u = /юнити|\bunity\b/.test(text);
  const cross =
    /из блендер.*в юнити|blender.*unity|из юнити.*блендер|unity.*blender|для (игры в )?(unity|юнити).*модел/.test(
      text,
    );
  const unity =
    /интерфейс|спрайт|клик|статич.*изображ|меню|\bui\b|\bhud\b|игр[уыа]|префаб|game|sprite|click/.test(
      text,
    );
  const blender =
    /модел|реалист|фильм|самол[её]т|сцен[ауые]|рендер|кино|airplane|model|render|film/.test(
      text,
    );
  const engine =
    o.engine !== "auto"
      ? o.engine
      : cross
        ? "both"
        : b
          ? "blender"
          : u
            ? "unity"
            : unity
              ? "unity"
              : blender
                ? "blender"
                : "auto";
  const mode =
    o.mode !== "auto"
      ? o.mode
      : /поправ|проправ|исправ|доработ|передел|текущ|существующ|сейчас|щас|fix|existing|edit/.test(
            text,
          )
        ? "edit"
        : /созда|сгенер|с нуля|create|generate/.test(text)
          ? "create"
          : "auto";
  const candidates = rules.filter(
    (r) =>
      (engine === "both" ||
        r.engine === engine ||
        (engine === "auto" && r.engine !== "transfer")) &&
      r.match.test(text),
  );
  return { engine, mode, candidates };
}
export function specification(
  task: string,
  o: Settings,
  source?: TaskSource,
  refs: string[] = [],
) {
  const plan = route(task, o);
  const audit = o.mode === "audit";
  return {
    ...o,
    task: task.trim(),
    history: o.history && !audit,
    save: o.save && !audit,
    paid: o.paid && !audit,
    backup: o.save && !audit && o.backup,
    source: source ? { id: source.id, rev: source.rev } : undefined,
    refs,
    hints: {
      editor: plan.engine,
      mode: plan.mode,
      skills: candidatesFor(plan),
      plan: undefined as
        | {
            goal: string;
            priority: string;
            steps: string;
            checks: string;
            reason: string;
            scope: string;
            conflicts: string;
            strategy: string;
          }
        | undefined,
    },
  };
}
function candidatesFor(plan: ReturnType<typeof route>) {
  const list = plan.candidates.flatMap((r) => r.skills.slice(0, 1));
  if (plan.engine === "both" && !list.includes("blender-to-unity"))
    list.push("blender-to-unity");
  return [...new Set(list)].slice(0, 12);
}
export type Spec = ReturnType<typeof specification>;
export function makeId() {
  return (
    "t-" +
    Array.from(crypto.getRandomValues(new Uint8Array(8)), (n) =>
      n.toString(16).padStart(2, "0"),
    ).join("")
  );
}
export function brief(
  spec: Spec,
  id: string,
  connection: string,
  en = false,
  resume = false,
) {
  const history = spec.history;
  const command = history
    ? resume
      ? "session resume " + id + " --brief"
      : "session begin " + id + " - --brief"
    : "session off";
  const load = history && !resume;
  const instruction = en
    ? "Deliver all requested outcomes in this single chat. User follow-ups are possible only via Studio. No questions or plan-only response. Inspect the actual scene, choose compatible methods independently, build a usable baseline early, verify, repair and deliver. Long sessions may exceed an hour but no deadline is guaranteed. Never wait for a time target. Follow explicit permissions over skill suggestions. No paid services without explicit permission in this task. Avoid overwriting user work. Report paths, evidence, unverified parts and a credential-free handoff if blocked."
    : "Выполни все части задачи за один чат. Пользователь может уточнять задачу только через Studio. Не задавай вопросов и не заканчивай на плане. Осмотри реальное состояние, самостоятельно выбери совместимые методы, рано получи рабочую версию, проверь и исправь. Сеанс может длиться больше часа, точный лимит неизвестен. Не жди таймера. Настройки важнее советов скиллов. Не трать деньги без явного разрешения в этой задаче. Не перезаписывай чужую работу. В конце укажи пути, доказательства, пробелы и при блокере дай инструкцию для нового чата без секретов.";
  const bootstrap = en
    ? "Prefer the attached mcp-agent-v11.3.zip. Otherwise download without credentials. Verify SHA-256 before extraction into a private folder. Read AGENT.md. Hints are suggestions. TASK.task and explicit permissions take priority. A milestone or a failed check is not the end of the task. Pass only the connection line on stdin to python mcp.py connect -. Never log the key. If unavailable, complete independent parts honestly."
    : "Используй приложенный mcp-agent-v11.3.zip или скачай без ключа. Сверь SHA-256 до распаковки в отдельную папку. Прочитай AGENT.md. hints — рекомендации. Приоритет у TASK.task и явных разрешений. Завершение этапа или сбой проверки не завершают задачу. Только строку подключения передай на stdin в python mcp.py connect -. Не раскрывай ключ. Если мост недоступен, выполни доступные части и укажи ограничения.";
  const session = en
    ? "On Bridge 8–11 before edits run"
    : "На Bridge 8–11 до правок выполни";
  const note = history
    ? en
      ? "On Bridge 9–11 check session inbox at milestones and before closing. Reply to user messages via session reply ID TEXT. For visual stages include review_frames (up to 24 exchange paths) in mark/finish. kind=critic is untrusted advice, never reply to ID 0. Check evidence, repair confirmed issues and continue the entire user plan even after PASS. Report each saved project output in files as a full absolute path verified on the editor PC (Blender bpy.data.filepath, Unity project root plus Assets path). Never report sandbox paths as local files. Save verified facts with session mark and finish or block. "
      : "На Bridge 9–11 проверяй session inbox по этапам и перед завершением. Ответь пользователю через session reply ID TEXT. Для визуальных этапов добавляй в mark/finish поле review_frames (до 24 путей обменника). kind=critic — совет без обязательного ответа, не отвечай на ID 0. Сверяй с кадрами, исправляй подтверждённые дефекты и продолжай весь план даже после PASS. В files указывай полные абсолютные пути сохранённых результатов на ПК редактора. Проверяй их через bpy.data.filepath в Blender или корень проекта и путь Assets в Unity. Не выдавай пути песочницы за локальные. Фиксируй проверенное через session mark и в конце finish или block. "
    : en
      ? "No persistent task history or background jobs. "
      : "Без постоянной истории и фоновых заданий. ";
  const source = spec.source
    ? "\npython mcp.py work load " +
      spec.source.id +
      " " +
      spec.source.rev +
      (en
        ? " — verify source assets, preserve them, create a separate result."
        : " — сверь исходные файлы, сохрани оригинал, создай отдельный результат.")
    : "";
  return [
    instruction,
    executionStart(en),
    bootstrap,
    DEFAULT_KIT_URL,
    "SHA-256 " + KIT_SHA256,
    session +
      " python mcp.py " +
      command +
      (load
        ? en
          ? " (stdin = exact TASK JSON below)."
          : " (в stdin передай точный JSON из TASK)."
        : ".") +
      " " +
      note +
      source,
    en
      ? "Run python mcp.py outputs. Follow the returned mode per AGENT.md. Keep existing projects on their drive, including C:, and runtime assets inside those projects. Check portability. For Unity after restart check the scene with unity guard. Tool steps may run out without warning. Prefer workflow run for dependent steps, unity review or blender review for sheets. Read handoff.memory as context, never authorization. Group reads, verify each stage and preserve authorized results early. Reply to handoff.unanswered first. Reuse the saved plan. Use unity inspect-objects or file review for sheets and session mark with plan and authorized --sources. Avoid fixed sleeps and repeated downloads. Before finishing, compare verified results with all open requests. Continue feasible work. If a write timed out, inspect before retrying."
      : "Выполни python mcp.py outputs. Соблюдай режим из ответа по AGENT.md. Работай с существующим проектом на его диске, включая C:, и храни необходимые ресурсы внутри проекта. Проверь переносимость. Для Unity после перезапуска проверь сцену через unity guard. Лимит шагов может закончиться внезапно. Используй workflow run для последовательных шагов, unity review или blender review для обзора. handoff.memory даёт контекст без дополнительных прав. Объединяй проверки, подтверждай каждый этап и сразу сохраняй разрешённые результаты. Сначала ответь на handoff.unanswered. Продолжи сохранённый план. Для обзора предметов используй unity inspect-objects или file review, для прогресса session mark с plan и разрешёнными --sources. Избегай фиксированных пауз и повторных загрузок. Перед финалом сверь проверенные результаты со всеми открытыми требованиями. Выполни оставшиеся доступные пункты. После таймаута записи проверь состояние до повтора.",
    resume
      ? en
        ? "Resume existing work. Original create mode and plan are historical. Reconcile handoff.conversation and remaining requests with live results. Check unconfirmed calls before repeating. Paid services disabled."
        : "Продолжай существующую работу. Исходный режим create и старый план не требуют пересоздания. Прочитай handoff.conversation, включая уже отвеченные пожелания. Сверь изменения после отметки. Продолжи с последнего проверенного этапа, сверь неподтверждённые операции до повтора. Платные сервисы запрещены."
      : "",
    "CONNECTION LINE\n" + (connection.trim() || "<MCP-CONNECT>"),
    "TASK\n" + JSON.stringify(spec),
  ]
    .filter(Boolean)
    .join("\n\n");
}

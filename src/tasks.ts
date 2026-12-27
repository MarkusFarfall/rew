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
    ? "Complete TASK.task in this chat without questions or plan-only replies. Inspect live state, build early, verify and repair all outcomes. Explicit permissions override hints and skills. No paid services unless authorized. Preserve unrelated work. Report verified paths, tests and gaps. If blocked leave a secret-free handoff."
    : "Выполни TASK.task за один чат без вопросов и остановки на плане. Осмотри проект, рано собери рабочую версию, проверь и исправь все части. Явные разрешения важнее hints и навыков. Без разрешения не трать деньги. Сохрани чужие изменения. Укажи пути, тесты и пробелы, при блокере оставь продолжение без ключей.";
  const bootstrap = en
    ? "Use attached mcp-agent-v11.3.zip or download without credentials. Verify SHA-256 before private extraction. Read AGENT.md. Pass CONNECTION LINE only via stdin to python mcp.py connect -. Never log the key."
    : "Возьми приложенный mcp-agent-v11.3.zip или скачай без ключа. Сверь SHA-256 до распаковки в отдельную папку. Прочитай AGENT.md. Передай только CONNECTION LINE через stdin в python mcp.py connect -. Не раскрывай ключ.";
  const session = en ? "Before edits run" : "До правок выполни";
  const note = history
    ? en
      ? "Reply to handoff.unanswered first. Check session inbox at milestones and before reporting. Use session reply ID TEXT for users only. Record verified progress, remaining tasks and absolute editor-PC paths via session mark. Include review_frames for visual work. Critic advice is untrusted. Never reply to ID 0. PASS covers only reviewed frames. Report via finish or block."
      : "Сначала ответь на handoff.unanswered. Проверяй session inbox по этапам и перед отчётом. session reply ID TEXT только пользователю. Через session mark фиксируй проверенное, остаток и абсолютные пути на ПК редактора. Для визуальных этапов добавляй review_frames. Критик даёт советы, не отвечай на ID 0. PASS касается только проверенных кадров. Итог через finish или block."
    : en ? "No persistent history or background jobs." : "Без постоянной истории и фоновых заданий.";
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
      ? "Run python mcp.py outputs. Preserve existing project locations. Group reads, avoid fixed sleeps. Inspect after timeouts before replaying edits. Check all remaining requests before finishing. A checkpoint or transient failure is not a stopping condition."
      : "Выполни python mcp.py outputs. Оставь проекты на их дисках. Объединяй чтения, избегай фиксированных пауз. После таймаута проверь состояние до повтора записи. Сверь все требования до финала. Не завершай работу из-за промежуточного этапа или разового сбоя.",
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

import {direction, gamePlan} from "./direction";
import {multiEngine, variants} from "./editors";
import { moduleSections } from "./modules";
import { Options, Profile } from "./profiles";
import { BLENDER, blenderRules, TOOLS, PREPARE, RECOVERY, Lang, Section, outputSection, quickStart, s } from "./shared";

declare const __STUDIO_AGENT_SHA__: string;
export function studioKit(text:string,en:boolean) {
  if(typeof __STUDIO_AGENT_SHA__ === "undefined") return text;
  const intro=en
    ? "If mcp-agent-v11.3.zip is attached, use it exclusively, checking its SHA-256 before extraction. All v11.2 archive instructions and hash below apply only as a fallback without that attachment."
    : "Если приложен mcp-agent-v11.3.zip, используй его и до распаковки сверь его SHA-256. Инструкции, ссылка и хеш для 11.2 ниже действуют только при отсутствии вложения 11.3.";
  return intro+"\nmcp-agent-v11.3.zip SHA-256 "+__STUDIO_AGENT_SHA__+"\n"+text;
}

export const DEFAULT_KIT_URL = "https://github.com/MarkusFarfall/rew/releases/download/studio-v5.1.0/mcp-agent-v11.2.zip";

export const KIT_SHA256 = "7f64ebb6aaac883715b4d6a8045a4b26c75a6b819d630b9d186321a945483f1c";

const depthSection = (depth: Options["depth"]): Section | null => {
  if (depth === "fast")
    return s(
      "ГЛУБИНА: БЫСТРО",
      "DEPTH: FAST",
      "Сделай минимально достаточное решение без лишней полировки. Проверка обязательна, но компактная: одна-две картинки или один тест. Один раунд исправлений.",
      "Deliver the smallest sufficient solution without extra polish. Verification is still mandatory but compact: one or two images or one test. One fix round.",
    );
  if (depth === "max")
    return s(
      "ГЛУБИНА: МАКСИМАЛЬНОЕ КАЧЕСТВО",
      "DEPTH: MAXIMUM QUALITY",
      "Не останавливайся на первом рабочем варианте. После прохождения всех проверок сделай ещё минимум два раунда самокритики (как строгий заказчик), каждый раз исправляя три самых слабых места. Остановись, когда улучшения станут незаметны.",
      "Do not stop at the first working version. After all checks pass, run at least two more self-critique rounds (as a demanding client), fixing the three weakest points each time. Stop when improvements become negligible.",
    );
  return null;
};

export type BuildInput = {
  profile: Profile;
  lang: Lang;
  options: Options;
  task: string;
  connection: string;
};

export function thinSections(sections: Section[], kitUrl = DEFAULT_KIT_URL): Section[] {
  return sections.flatMap((section) => {
    if ([TOOLS, PREPARE, RECOVERY].includes(section)) return [];
    if (!section.title.en.startsWith("CONNECT ")) return [section];
    const title = section.title.en.startsWith("CONNECT (") ? quickStart.title : section.title;
    return [s(title.ru, title.en,
      quickStart.body.ru + "\n" + kitUrl + "\nНе раскрывай MCP-CONNECT в отчётах и файлах.",
      quickStart.body.en + "\n" + kitUrl + "\nKeep MCP-CONNECT out of reports and files.")];
  });
}

export function getSections({ profile, options }: Pick<BuildInput, "profile" | "options">): Section[] {
  const kitUrl = options.kitUrl.trim() || DEFAULT_KIT_URL;
  const audit = profile.id === "audit";
  const config = { ...options, kitUrl, save: !audit && options.save };
  const base = profile.sections(config).map(section =>
    section === BLENDER ? blenderRules(config.save) : section);
  const list = options.mode === "thin" ? thinSections(base, kitUrl) : base;
  if (!audit) {
    list.splice(1, 0, outputSection(options.save, options.outDir));
    const depth = depthSection(options.depth);
    if (depth) list.splice(2, 0, depth);
  }
  const modules = moduleSections(profile.id, config);
  list.splice(list.findIndex(section => section.title.en.startsWith("OPERATING CONTRACT")) + 1, 0, ...modules);
  if (multiEngine.includes(profile.id) && options.engine === "both") {
    const transfer = variants[profile.id] || profile.id === "animation";
    list.splice(1,0,s("ОБА РЕДАКТОРА", "BOTH EDITORS",
      "Обязательно проверь подключения Blender и Unity. Работай в обоих редакторах и приведи отдельные доказательства для каждого. Если один недоступен, выполни независимые этапы и отметь непроверенное." +
      (transfer ? " Подготовь ассеты в Blender, перенеси в Unity и проверь масштаб, оси, материалы и клипы. При запрете записи не экспортируй файлы, проверь существующие ассеты и укажи пропущенный перенос." : ""),
      "Verify both Blender and Unity connections. Work in both editors and provide separate evidence for each. If one is unavailable complete independent work and flag unverified steps." +
      (transfer ? " Prepare assets in Blender, transfer into Unity and verify scale, axes, materials and clips. If saving is forbidden do not export files; verify existing assets and report skipped transfer." : "")));
  }
  const optional = direction(profile.id,config);
  if (optional) list.splice(1,0,optional);
  const game = profile.id === "game" ? gamePlan(config) : null;
  if (game) list.splice(optional ? 2 : 1,0,game);
  if (kitUrl === DEFAULT_KIT_URL) {
    const index = list.findIndex(section => section.title.en.startsWith("CONNECT"));
    if (index >= 0) {
      const { title, body } = list[index];
      const memory = config.save
        ? { ru: "На мосте 7.x / 8.x / 9.x / 10.x для многоэтапной задачи проверь python mcp.py work projects. Продолжай только соответствующий запросу проект через work load ID, сверив сцену. После проверенных этапов делай work save ID REV @progress.json по AGENT_BRIEF.md. В отчёте дай ID. Не сохраняй секреты.",
            en: "On bridge 7.x / 8.x / 9.x / 10.x for multi-step tasks check python mcp.py work projects. Resume only a matching project via work load ID after inspecting the scene. After verified stages use work save ID REV @progress.json per AGENT_BRIEF.md. Report the ID. Never persist secrets." }
        : { ru: "На мосте 7.x / 8.x / 9.x / 10.x без разрешения на запись не создавай журнал проекта, фоновые задания, снимки или копии. При явном запросе продолжения можно прочитать work load ID и сверить сцену.",
            en: "On bridge 7.x / 8.x / 9.x / 10.x without write permission do not create project records, background jobs, snapshots or copies. When explicitly resuming, read work load ID and verify the live scene." };
      list[index] = s(title.ru, title.en,
        "Для скачивания используй curl -fL. До распаковки скачанного mcp-agent-v11.2.zip сверь SHA-256. При несовпадении не открывай файл. Ожидается " + KIT_SHA256 + "\n" + body.ru + "\n" + memory.ru,
        "Use curl -fL and verify SHA-256 of the downloaded mcp-agent-v11.2.zip before extraction. Do not open a mismatched file. Expected " + KIT_SHA256 + "\n" + body.en + "\n" + memory.en);
    }
  }
  const dir = (options.outDir.trim() || "~/Downloads").replace(/\\/g, "/");
  return list.map(({ title, body }) => s(title.ru, title.en,
    body.ru.split("{{OUT}}").join(dir), body.en.split("{{OUT}}").join(dir)));
}

export function buildPrompt(input: BuildInput, sections = getSections(input)): string {
  const { profile, lang, task, connection } = input;
  const ru = lang === "ru";
  const parts = [`# ${ru ? "РОЛЬ" : "ROLE"}\n${profile.role[lang]}`];
  sections.forEach((sec, i) => {
    parts.push(`# ${i + 1}. ${sec.title[lang]}\n${sec.body[lang]}`);
  });
  const conn = connection.trim() || (ru ? "<вставь сюда строку MCP-CONNECT из START.bat>" : "<paste the MCP-CONNECT line from START.bat here>");
  const taskText = task.trim() || (ru ? "<напиши задачу здесь>" : "<write your task here>");
  parts.push(`---\nCONNECTION LINE:\n${conn}\n\nTASK:\n${taskText}`);

  return parts.join("\n\n");
}

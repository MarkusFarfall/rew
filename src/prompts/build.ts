import { moduleSections } from "./modules";
import { Options, Profile } from "./profiles";
import { BLENDER, blenderRules, TOOLS, PREPARE, RECOVERY, Lang, Section, outputSection, quickStart, s } from "./shared";

export const DEFAULT_KIT_URL = "https://filebin.net/lvbweg6z9eplgmxj/mcp-bridge-kit-v6.zip";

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
    if (!section.title.en.startsWith("CONNECT (")) return [section];
    return [s(quickStart.title.ru, quickStart.title.en,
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

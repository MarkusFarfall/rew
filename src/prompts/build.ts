import { Options, Profile } from "./profiles";
import { Lang, Section, outputSection, quickStart, s } from "./shared";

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

// What survives in a thin prompt: priorities, the one-shot contract, the domain
// rules, the profile's first subject-specific section and the report. The full
// connect/tools/prepare blocks are replaced by a compact quick start.
const KEEP_TITLES =
  /ПРИОРИТЕТЫ|PRIORITIES|КУДА СОХРАНЯТЬ|OUTPUT LOCATION|РЕЖИМ РАБОТЫ|OPERATING CONTRACT|ПРОВЕРКА|VERIFY|ДОКАЖИ|PROVE IT WORKS|ОТЧЁТ|REPORT|ФОРМАТ ОТВЕТА|ANSWER FORMAT/i;
const DOMAIN_TITLES = /^(BLENDER|UNITY)/i;
// Meta blocks that thin mode replaces with the compact quick start.
const DROP_TITLES =
  /ПОДКЛЮЧЕНИЕ|CONNECT|ИНСТРУМЕНТЫ|TOOLS|ПОДГОТОВКА|PREPARE|КОГДА ЧТО-ТО НЕ РАБОТАЕТ|WHEN SOMETHING FAILS|ОБЯЗАТЕЛЬНО ПРОЧИТАЙ|MANDATORY SKILLS|ФИНАЛ|FINISH/i;

export function thinSections(sections: Section[]): Section[] {
  const title = (sec: Section) => `${sec.title.ru} ${sec.title.en}`;
  const isKeep = (sec: Section) =>
    KEEP_TITLES.test(title(sec)) || DOMAIN_TITLES.test(sec.title.ru) || DOMAIN_TITLES.test(sec.title.en);
  const firstSpecific = sections.findIndex((sec) => !isKeep(sec) && !DROP_TITLES.test(title(sec)));
  const out = sections.filter((sec, i) => isKeep(sec) || i === firstSpecific);
  const idx = out.findIndex((sec) => /ПРИОРИТЕТЫ|PRIORITIES/i.test(title(sec)));
  out.splice(idx + 1, 0, quickStart);
  return out;
}

export function getSections({ profile, options }: Pick<BuildInput, "profile" | "options">): Section[] {
  const base = profile.sections({ ...options, kitUrl: options.kitUrl.trim() || DEFAULT_KIT_URL });
  let list = options.mode === "thin" ? thinSections(base) : base;
  list.splice(1, 0, outputSection(options.save, options.outDir));
  const depth = depthSection(options.depth);
  if (depth) list.splice(2, 0, depth);
  return list;
}

export function buildPrompt(input: BuildInput): string {
  const { profile, lang, task, connection } = input;
  const ru = lang === "ru";
  const parts = [`# ${ru ? "РОЛЬ" : "ROLE"}\n${profile.role[lang]}`];
  getSections(input).forEach((sec, i) => {
    parts.push(`# ${i + 1}. ${sec.title[lang]}\n${sec.body[lang]}`);
  });
  const conn = connection.trim() || (ru ? "<вставь сюда строку MCP-CONNECT из START.bat>" : "<paste the MCP-CONNECT line from START.bat here>");
  const taskText = task.trim() || (ru ? "<напиши задачу здесь>" : "<write your task here>");
  parts.push(`---\nCONNECTION LINE:\n${conn}\n\nTASK:\n${taskText}`);
  const outDir = (input.options.outDir.trim() || "~/Downloads").replace(/\\/g, "/");
  return parts.join("\n\n").split("{{OUT}}").join(outDir);
}

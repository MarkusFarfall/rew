import { useEffect, useMemo, useState } from "react";
import { PROFILES, Options, Profile } from "./prompts/profiles";
import { DEFAULT_KIT_URL, buildPrompt, getSections } from "./prompts/build";
import { Lang } from "./prompts/shared";
import { Guide } from "./Info";

type Tab = "prompt" | "guide";

const AREA: Record<Profile["area"], { label: string; cls: string }> = {
  all: { label: "Всё", cls: "bg-emerald-100 text-emerald-800" },
  blender: { label: "Blender", cls: "bg-orange-100 text-orange-800" },
  unity: { label: "Unity", cls: "bg-sky-100 text-sky-800" },
  both: { label: "Blender + Unity", cls: "bg-stone-200 text-stone-700" },
};

const load = (key: string, fallback: string) => {
  try {
    return localStorage.getItem(key) ?? fallback;
  } catch {
    return fallback;
  }
};
const save = (key: string, value: string) => {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* storage unavailable */
  }
};

async function copyText(text: string) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const el = document.createElement("textarea");
    el.value = text;
    el.style.position = "fixed";
    el.style.opacity = "0";
    document.body.appendChild(el);
    el.select();
    const ok = document.execCommand("copy");
    el.remove();
    return ok;
  }
}

function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/markdown;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// Pick the profile whose keywords best match the task text.
function suggest(task: string): Profile | null {
  const text = task.toLowerCase();
  if (text.trim().length < 6) return null;
  let best: Profile | null = null;
  let score = 0;
  for (const p of PROFILES) {
    const hits = p.keywords.filter((k) => text.includes(k)).length;
    if (hits > score) {
      best = p;
      score = hits;
    }
  }
  return best ?? PROFILES[0];
}

function Seg<T extends string>({ value, onChange, items }: { value: T; onChange: (v: T) => void; items: [T, string][] }) {
  return (
    <div className="inline-flex flex-wrap rounded-lg border border-stone-300 bg-white p-0.5">
      {items.map(([v, label]) => (
        <button
          key={v}
          onClick={() => onChange(v)}
          aria-pressed={value === v}
          className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${value === v ? "bg-stone-900 text-white" : "text-stone-600 hover:text-stone-900"}`}
        >
          {label}
        </button>
      ))}
    </div>
  );
}

export default function App() {
  const [id, setId] = useState(() => load("pf-id", "universal"));
  const [lang, setLang] = useState<Lang>(() => (load("pf-lang", "ru") === "en" ? "en" : "ru"));
  const [task, setTask] = useState(() => load("pf-task", ""));
  const [connection, setConnection] = useState(""); // a password: never persisted
  const [options, setOptions] = useState<Options>({
    scene: false,
    still: false,
    video: false,
    paid: false,
    mode: "full",
    depth: "standard",
    save: load("pf-save", "1") === "1",
    outDir: load("pf-outdir", ""),
    kitUrl: DEFAULT_KIT_URL,
  });
  const [tab, setTab] = useState<Tab>("prompt");
  const [toast, setToast] = useState("");

  useEffect(() => save("pf-id", id), [id]);
  useEffect(() => save("pf-lang", lang), [lang]);
  useEffect(() => save("pf-task", task), [task]);
  useEffect(() => save("pf-save", options.save ? "1" : "0"), [options.save]);
  useEffect(() => save("pf-outdir", options.outDir), [options.outDir]);
  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(""), 2500);
    return () => clearTimeout(t);
  }, [toast]);

  const profile = PROFILES.find((p) => p.id === id) ?? PROFILES[0];
  const input = { profile, lang, options, task, connection };
  const full = useMemo(() => buildPrompt(input), [profile, lang, options, task, connection]);
  const sections = getSections(input);
  const hint = suggest(task);

  const copy = async (text: string, msg: string) => setToast((await copyText(text)) ? msg : "Не удалось скопировать — выдели текст вручную");

  const downloadAll = () => {
    const out = PROFILES.flatMap((p) =>
      (["ru", "en"] as Lang[]).map(
        (l) => `\n\n<!-- ========== ${p.name[l]} [${l.toUpperCase()}] ========== -->\n\n${buildPrompt({ profile: p, lang: l, options, task: "", connection: "" })}`,
      ),
    ).join("\n");
    download("all-prompts-ru-en.md", out.trim());
  };

  const set = <K extends keyof Options>(k: K, v: Options[K]) => setOptions((o) => ({ ...o, [k]: v }));

  return (
    <div className="min-h-screen">
      <header className="border-b border-stone-900/10 bg-stone-900 text-stone-100">
        <div className="mx-auto flex max-w-7xl flex-wrap items-end justify-between gap-4 px-4 py-7 sm:px-8">
          <div>
            <p className="font-mono text-xs uppercase tracking-[0.2em] text-orange-400">MCP Bridge Kit v6 · Blender ⇄ Unity</p>
            <h1 className="mt-2 font-display text-2xl font-semibold sm:text-3xl">Мастерская промтов</h1>
            <p className="mt-2 max-w-xl text-sm text-stone-400">
              {PROFILES.length} инструкций для агента на русском и английском. Выбери профиль, впиши задачу, скопируй целиком.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button onClick={downloadAll} className="rounded-lg border border-stone-600 px-4 py-2 text-sm hover:border-orange-400 hover:text-orange-300">
              ⬇ Все промты (RU + EN)
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto grid max-w-7xl gap-6 px-4 py-6 sm:px-8 lg:grid-cols-[300px_minmax(0,1fr)]">
        <nav aria-label="Профили" className="flex gap-2 overflow-x-auto pb-2 lg:flex-col lg:overflow-visible lg:pb-0">
          {PROFILES.map((p) => {
            const active = p.id === profile.id;
            return (
              <button
                key={p.id}
                onClick={() => {
                  setId(p.id);
                  setTab("prompt");
                }}
                aria-pressed={active}
                className={`min-w-60 rounded-xl border p-3 text-left transition lg:min-w-0 ${
                  active ? "border-stone-900 bg-white shadow-[4px_4px_0_0_#ea580c]" : "border-stone-300 bg-white/60 hover:border-stone-500"
                }`}
              >
                <span className="flex items-center gap-2 font-semibold">
                  <span aria-hidden>{p.icon}</span>
                  {p.name.ru}
                </span>
                <span className="mt-1 block text-xs leading-snug text-stone-500">{p.tagline.ru}</span>
              </button>
            );
          })}
        </nav>

        <div className="min-w-0 space-y-5">
          <Seg<Tab>
            value={tab}
            onChange={setTab}
            items={[
              ["prompt", "Промт"],
              ["guide", "Как запускать"],
            ]}
          />

          {tab === "guide" && <Guide />}

          {tab === "prompt" && (
            <>
              <section className="rounded-2xl border border-stone-300 bg-white p-4 sm:p-6">
                <div className="flex flex-wrap items-center gap-3">
                  <h2 className="font-display text-lg font-semibold">
                    {profile.icon} {profile.name.ru}
                  </h2>
                  <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${AREA[profile.area].cls}`}>{AREA[profile.area].label}</span>
                </div>

                <label className="mt-4 block text-sm font-medium" htmlFor="task">
                  Твоя задача <span className="font-normal text-stone-500">— подставится в конец промта</span>
                </label>
                <textarea
                  id="task"
                  value={task}
                  onChange={(e) => setTask(e.target.value)}
                  rows={3}
                  placeholder={`Например: ${profile.example.ru}`}
                  className="mt-1 w-full rounded-lg border border-stone-300 bg-stone-50 p-3 text-sm focus:border-orange-500 focus:outline-none"
                />
                <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
                  <button className="text-orange-700 underline underline-offset-2" onClick={() => setTask(profile.example[lang])}>
                    вставить пример
                  </button>
                  {hint && hint.id !== profile.id && (
                    <button className="rounded-full bg-orange-100 px-3 py-1 text-orange-900 hover:bg-orange-200" onClick={() => setId(hint.id)}>
                      Под эту задачу лучше: {hint.icon} {hint.name.ru} →
                    </button>
                  )}
                </div>

                <label className="mt-4 block text-sm font-medium" htmlFor="conn">
                  Строка MCP-CONNECT <span className="font-normal text-stone-500">— необязательно; это пароль, сайт её не сохраняет и не отправляет</span>
                </label>
                <input
                  id="conn"
                  type="password"
                  autoComplete="off"
                  value={connection}
                  onChange={(e) => setConnection(e.target.value)}
                  placeholder="MCP-CONNECT https://…#…"
                  className="mt-1 w-full rounded-lg border border-stone-300 bg-stone-50 p-2.5 font-mono text-sm focus:border-orange-500 focus:outline-none"
                />

                {profile.id === "blender" && (
                  <fieldset className="mt-5 rounded-xl border border-stone-200 p-4">
                    <legend className="px-1 text-sm font-semibold">Что добавить к реалистичной модели</legend>
                    <div className="flex flex-wrap gap-4 text-sm">
                      {([["scene", "Сцена и окружение"], ["still", "Рендер кадра"], ["video", "Видео"]] as const).map(([key, label]) => (
                        <label key={key} className="flex cursor-pointer items-center gap-2">
                          <input type="checkbox" className="size-4 accent-orange-600" checked={options[key]}
                            onChange={(event) => set(key, event.target.checked)} />
                          {label}
                        </label>
                      ))}
                    </div>
                    <p className="mt-2 text-xs text-stone-600">
                      Без галочек — только модель с PBR-материалами. Видео можно выбрать отдельно.
                      {!options.save && " Сохранение отключено — результат останется в Blender."}
                    </p>
                  </fieldset>
                )}

                <div className="mt-5 flex flex-wrap items-end gap-x-8 gap-y-4">
                  <div>
                    <p className="mb-1 text-sm font-medium">Язык промта</p>
                    <Seg<Lang>
                      value={lang}
                      onChange={setLang}
                      items={[
                        ["ru", "Русский"],
                        ["en", "English"],
                      ]}
                    />
                  </div>
                  <div>
                    <p className="mb-1 text-sm font-medium">Глубина</p>
                    <Seg<Options["depth"]>
                      value={options.depth}
                      onChange={(v) => set("depth", v)}
                      items={[
                        ["fast", "Быстро"],
                        ["standard", "Обычно"],
                        ["max", "Максимум"],
                      ]}
                    />
                  </div>
                  <div>
                    <p className="mb-1 text-sm font-medium">Тип промта</p>
                    <Seg<Options["mode"]>
                      value={options.mode}
                      onChange={(v) => set("mode", v)}
                      items={[
                        ["full", "Полный"],
                        ["thin", "Тонкий"],
                      ]}
                    />
                    <p className="mt-1 text-xs text-stone-500">Тонкий — только ключевые разделы и проверка, на 25–45% короче.</p>
                  </div>
                  {profile.id !== "audit" && (
                    <div className="space-y-1.5 text-sm">
                      <label className="flex cursor-pointer items-center gap-2">
                        <input type="checkbox" className="size-4 accent-orange-600" checked={options.paid} onChange={(e) => set("paid", e.target.checked)} />
                        Разрешить платную генерацию
                      </label>
                    </div>
                  )}
                </div>

                <div className="mt-4 rounded-lg border border-stone-300 bg-stone-50 p-3">
                  <label className="flex cursor-pointer items-center gap-2 text-sm font-medium">
                    <input type="checkbox" className="size-4 accent-orange-600" checked={options.save} onChange={(e) => set("save", e.target.checked)} />
                    Сохранять результат на диск
                  </label>
                  {options.save && (
                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      <label className="text-sm" htmlFor="outdir">Папка для результата</label>
                      <input
                        id="outdir"
                        value={options.outDir}
                        onChange={(e) => set("outDir", e.target.value)}
                        placeholder="D:/my-renders"
                        className="min-w-0 flex-1 rounded-lg border border-stone-300 bg-white p-2 font-mono text-xs focus:border-orange-500 focus:outline-none"
                      />
                    </div>
                  )}
                  <p className="mt-2 text-xs text-stone-500">
                    {options.save
                      ? "Пустая строка = ~/Downloads. Путь попадёт в промт и перекроет все прочие пути сохранения."
                      : "Агент не будет ничего писать на диск: покажет результат и подскажет, куда сохранить в следующем чате."}
                  </p>
                </div>

                <details className="mt-4 text-sm">
                  <summary className="cursor-pointer text-stone-500">Ссылка на архив набора</summary>
                  <input
                    aria-label="Ссылка на архив"
                    value={options.kitUrl}
                    onChange={(e) => set("kitUrl", e.target.value)}
                    className="mt-2 w-full rounded-lg border border-stone-300 bg-stone-50 p-2 font-mono text-xs"
                  />
                  <p className="mt-1 text-xs text-stone-500">Текущая ссылка filebin истекает 31.12.2026. Надёжнее прикладывать zip прямо в чат.</p>
                </details>
              </section>

              <section className="overflow-hidden rounded-2xl bg-stone-900 text-stone-200">
                <div className="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-3 border-b border-stone-700 bg-stone-900 px-4 py-3">
                  <p className="font-mono text-xs text-stone-400">
                    {lang.toUpperCase()} · {sections.length} разделов · {full.length.toLocaleString("ru-RU")} символов
                  </p>
                  <div className="flex gap-2">
                    <button
                      onClick={() => download(`prompt-${profile.id}-${lang}.md`, buildPrompt({ ...input, connection: "" }))}
                      className="rounded-lg border border-stone-600 px-3 py-1.5 text-sm hover:border-stone-300"
                      title="В файл строка подключения не попадает"
                    >
                      Скачать .md
                    </button>
                    <button onClick={() => copy(full, "Промт скопирован")} className="rounded-lg bg-orange-600 px-4 py-1.5 text-sm font-semibold text-white hover:bg-orange-500">
                      Копировать всё
                    </button>
                  </div>
                </div>
                <div className="max-h-[75vh] space-y-6 overflow-y-auto p-4 font-mono text-[13px] leading-relaxed sm:p-6">
                  <Block title={`# ${lang === "ru" ? "РОЛЬ" : "ROLE"}`} body={profile.role[lang]} />
                  {sections.map((sec, i) => (
                    <Block key={`${profile.id}-${i}`} title={`# ${i + 1}. ${sec.title[lang]}`} body={sec.body[lang]} />
                  ))}
                  <Block title="---" body={full.slice(full.lastIndexOf("---\nCONNECTION LINE:") + 4).replace(connection.trim() || "\0", "•••••• (скрыто на экране, копируется)")} />
                </div>
              </section>
            </>
          )}
        </div>
      </main>

      <div aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-6 flex justify-center px-4">
        {toast && <div className="rounded-full bg-stone-900 px-5 py-2.5 text-sm text-white shadow-xl ring-1 ring-orange-500">{toast}</div>}
      </div>
    </div>
  );
}

function Block({ title, body }: { title: string; body: string }) {
  return (
    <div>
      <h3 className="mb-1.5 font-semibold text-orange-400">{title}</h3>
      <p className="whitespace-pre-wrap break-words">{body}</p>
    </div>
  );
}

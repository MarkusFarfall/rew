import { Modules } from "./Modules";
import { memo, useEffect, useRef, useMemo, useState } from "react";
import { PROFILES, Options, Profile } from "./prompts/profiles";
import { DEFAULT_KIT_URL, buildPrompt, getSections } from "./prompts/build";
import { Lang } from "./prompts/shared";
import { Guide } from "./Info";

import { logo, disk, downloadIcon, help, copyIcon } from "./Icons";

const tabs = { profiles: "Профили (" + PROFILES.length + ")", builder: "Конструктор", preview: "Промт" };
const areas = { all: "Общий", unity: "Unity", blender: "Blender", both: "Оба" };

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
  const unity = /unity|юнити/.test(text);
  const blender = /blender|блендер/.test(text);
  let best: Profile | null = null;
  let score = 0;
  for (const p of PROFILES) {
    if (unity && !blender && p.area === "blender") continue;
    if (blender && !unity && p.area === "unity") continue;
    const hits = p.keywords.filter(k => text.includes(k) && !["unity", "юнити", "blender", "блендер"].includes(k)).length;
    if (hits > score) {
      best = p;
      score = hits;
    }
  }
  return best;
}

function Seg<T extends string>({ value, onChange, items }: { value: T; onChange: (v: T) => void; items: [T, string][] }) {
  return (
    <div className="segmented">
      {items.map(([v, label]) => (
        <button
          key={v}
          onClick={() => onChange(v)}
          aria-pressed={value === v}
          className={value === v ? "seg-btn active" : "seg-btn"}
        >
          {label}
        </button>
      ))}
    </div>
  );
}

function savedSettings(): Partial<Options> {
  try {
    const saved = JSON.parse(load("pf-options-v1", "{}"));
    if (!saved?.modules || !saved.choices || typeof saved.extraSkills !== "string") return {};
    return { ...saved, paid: false };
  } catch {
    return {};
  }
}

const Signal = memo(function Signal({ variant }: { variant: string }) {
  return (
    <div className={"signal " + variant} aria-hidden="true">
      {Array.from({ length: 36 }, (_, i) => (
        <i key={i} style={{ transform: "rotate(" + (i * 5) + "deg) translateX(24px) rotateY(" + (i * 10) + "deg)" }} />
      ))}
    </div>
  );
});

export default function App() {
  const [id, setId] = useState(() => load("pf-id", "universal"));
  const [lang, setLang] = useState<Lang>(() => (load("pf-lang", "ru") === "en" ? "en" : "ru"));
  const [task, setTask] = useState(() => load("pf-task", ""));
  const [connection, setConnection] = useState(""); // a password: never persisted
  const [options, setOptions] = useState<Options>(() => ({
    modules: {},
    choices: {},
    engine: "auto",
    duration: 10,
    fps: 30,
    resolution: "1920×1080",
    extraSkills: "",
    scene: false,
    still: false,
    video: false,
    paid: false,
    mode: "full",
    depth: "standard",
    ...savedSettings(),
    save: load("pf-save", "1") === "1",
    outDir: load("pf-outdir", ""),
    kitUrl: DEFAULT_KIT_URL,
  }));
  const [area, setArea] = useState("all");
  const [tab, setTab] = useState("builder");
  const column = (key: string) => tab === key ? "col mobile-active" : "col";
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
  const visible = PROFILES.filter(p => area === "all" || p.area === area || p.area === "both" || p.area === "all");
  const input = { profile, lang, options, task, connection };
  const sections = useMemo(() => getSections({ profile, options }), [profile, options]);
  const full = buildPrompt(input, sections);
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

  const guide = useRef<HTMLDialogElement>(null);
  const title = (p: Profile) => p.id === "blender" ? "Blender: реализм" : p.name.ru;
  const tag = (p: Profile) => <span className={"tag tag-" + (p.area === "all" || p.area === "both" ? "neutral" : p.area)}>{areas[p.area]}</span>;
  const preview = buildPrompt({ ...input, connection: connection.trim() ? "•••••• (скрыто на экране)" : "" }, sections);
  const choose = (p: Profile) => {
    setId(p.id);
    setTab("builder");
  };
  const saveSettings = () => {
    try {
      const snapshot = { ...options, paid: false, kitUrl: DEFAULT_KIT_URL };
      localStorage.setItem("pf-options-v1", JSON.stringify(snapshot));
      setToast("Настройки сохранены в этом браузере");
    } catch {
      setToast("Браузер запретил сохранение настроек");
    }
  };

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <div className="emblem" aria-hidden>{logo}</div>
          <span className="brand-title">Мастерская промтов</span>
          <span className="brand-ver">MCP Bridge Kit v6</span>
        </div>
        <div className="topbar-actions">
          <div className="lang-toggle" role="group" aria-label="Язык промта">
            {(["ru", "en"] as const).map(l => (
              <button key={l} className={lang === l ? "lang-btn active" : "lang-btn"} aria-pressed={lang === l} onClick={() => setLang(l)}>{l.toUpperCase()}</button>
            ))}
          </div>
          <button className="btn btn-ghost" onClick={saveSettings} title="Сохранить настройки в браузере без пароля, ссылки и платной генерации" aria-label="Сохранить настройки">{disk}<span className="btn-text-hide-sm">Сохранить</span></button>
          <button className="btn btn-ghost" id="all" onClick={downloadAll} title="Выгрузить 16 профилей на двух языках" aria-label="Выгрузить всё">{downloadIcon}<span className="btn-text-hide-sm">Выгрузить всё</span></button>
          <button className="btn btn-ghost" aria-label="Инструкция" onClick={() => guide.current?.showModal()}>{help}<span className="btn-text-hide-sm">Инструкция</span></button>
        </div>
      </header>
      <nav className="mobile-tabs" aria-label="Разделы конструктора">
        {Object.entries(tabs).map(([key, label]) => (
          <button key={key} className={tab === key ? "mobile-tab active" : "mobile-tab"} aria-pressed={tab === key} onClick={() => setTab(key)}>{label}</button>
        ))}
      </nav>
      <main className="workspace">
        <section className={column("profiles")} aria-label="Профили">
          <div className="profiles-panel">
            <div className="panel-head">
              <div className="panel-title-row"><span className="panel-title">Профили</span><span className="count-badge">{visible.length}</span></div>
              <div className="filter-bar" role="group" aria-label="Фильтр движка">
                {(["all", "blender", "unity"] as const).map(key => (
                  <button className={area === key ? "filter-pill active" : "filter-pill"} key={key} aria-pressed={area === key} onClick={() => setArea(key)}>{key === "all" ? "Все" : areas[key]}</button>
                ))}
              </div>
            </div>
            <div className="profile-list">
              {visible.map(p => (
                <button key={p.id} className={profile === p ? "profile-card active" : "profile-card"} aria-pressed={profile === p} onClick={() => choose(p)}>
                  <span className="profile-card-top"><span className="profile-name">{title(p)}</span>{tag(p)}</span>
                  <span className="profile-desc">{p.tagline.ru}</span>
                </button>
              ))}
            </div>
          </div>
        </section>
        <section className={column("builder")} aria-label="Конструктор">
          <div className="builder-panel" key={profile.id}>
            <div className="builder-header">
              <Signal variant={profile.area} />
              <div className="builder-title-wrap">
                <div className="builder-title-line"><h1 className="builder-title">{title(profile)}</h1>{tag(profile)}</div>
                <p className="builder-sub">{profile.tagline.ru}</p>
              </div>
            </div>
            <div className="form-group">
              <div className="label-row">
                <label className="form-label" htmlFor="task">Задача или пример</label>
                {task ? <button className="label-action" onClick={() => setTask("")}>Очистить</button> :
                  <button className="label-action" onClick={() => setTask(profile.example[lang])}>Вставить пример</button>}
              </div>
              <textarea id="task" className="task-input" value={task} onChange={e => setTask(e.target.value)} placeholder={profile.example[lang]} />
              {hint && hint !== profile && <button className="label-action" onClick={() => { setArea("all"); choose(hint); }}>Подойдёт профиль «{title(hint)}» →</button>}
            </div>
            {profile.id === "blender" && (
              <div className="form-group">
                <div className="label-row"><span className="form-label">Добавить к модели</span><span className="options-box-hint">Независимый выбор</span></div>
                <div className="chips-wrap">
                  {([["scene", "Окружение"], ["still", "Рендер кадра"], ["video", "Видео"]] as const).map(([key, label]) => (
                    <button className={options[key] ? "module-chip selected" : "module-chip"} aria-pressed={options[key]} key={key} onClick={() => set(key, !options[key])}>
                      <span className="play-badge" aria-hidden>✓</span>{label}
                    </button>
                  ))}
                </div>
                <span className="mcp-sub">Без дополнений — только модель с PBR-материалами.</span>
              </div>
            )}
            <Modules id={profile.id} options={options} set={set} />
            <div className="controls-grid">
              <div className="form-group">
                <span className="form-label">Формат промта</span>
                <Seg<Options["mode"]> value={options.mode} onChange={v => set("mode", v)} items={[["full", "Полный"], ["thin", "Тонкий"]]} />
              </div>
              {profile.id !== "audit" && <div className="form-group">
                <span className="form-label">Глубина проработки</span>
                <Seg<Options["depth"]> value={options.depth} onChange={v => set("depth", v)} items={[["fast", "Быстро"], ["standard", "Обычно"], ["max", "Максимум"]]} />
              </div>}
            </div>
            <div className="mcp-bar">
              <div className="mcp-info">
                <label className="mcp-title" htmlFor="conn">MCP-CONNECT (необязательно)</label>
                <span className="mcp-sub">Пароль попадёт только в скопированный промт. Он не сохраняется в браузере и файлах.</span>
              </div>
              <input id="conn" className="field" type="password" autoComplete="off" placeholder="MCP-CONNECT https://…" value={connection} onChange={e => setConnection(e.target.value)} />
            </div>
            {profile.id !== "audit" && <div className="mcp-bar">
              <label><input type="checkbox" checked={options.save} onChange={e => set("save", e.target.checked)} />Сохранять результат на диск</label>
              {options.save && <input className="field" aria-label="Папка для экспорта" placeholder="~/Downloads" value={options.outDir} onChange={e => set("outDir", e.target.value)} />}
              <label><input type="checkbox" checked={options.paid} onChange={e => set("paid", e.target.checked)} />Разрешить платную генерацию</label>
            </div>}
            <details className="options-box">
              <summary>Ссылка на архив MCP Bridge Kit</summary>
              <input className="field" aria-label="Ссылка на архив" value={options.kitUrl} onChange={e => set("kitUrl", e.target.value)} />
              <p className="mcp-sub">Срок действия стандартной ссылки — до 31.12.2026. Можно приложить ZIP к чату.</p>
            </details>
          </div>
        </section>
        <section className={column("preview")} aria-label="Предпросмотр">
          <div className="preview-panel">
            <div className="preview-head">
              <span className="panel-title">Живой предпросмотр</span>
              <span className="count-badge">{full.length.toLocaleString("ru-RU")} симв.</span>
            </div>
            <div className="preview-meta">
              {tag(profile)}<span className="tag tag-neutral">{lang.toUpperCase()}</span>
              <span className="tag tag-neutral">{options.mode === "full" ? "Полный" : "Тонкий"}</span>
              <span className="tag tag-blender">MCP v6</span>
            </div>
            <div className="preview-output" key={profile.id + lang} tabIndex={0}>
              {preview.split(/^(# .+)$/gm).map((part, index) =>
                index % 2 ? <strong key={index}>{part}</strong> : part)}
            </div>
            <div className="preview-footer">
              <button className="btn btn-primary" onClick={() => copy(full, "Промт скопирован")}>{copyIcon} Копировать промт</button>
              <button className="btn btn-control" id="download" onClick={() => download("prompt-" + profile.id + "-" + lang + ".md", buildPrompt({ ...input, connection: "" }, sections))}>{downloadIcon} Скачать .md</button>
            </div>
          </div>
        </section>
      </main>
      <dialog ref={guide} className="modal" aria-labelledby="guideTitle" onClick={e => { if (e.target === e.currentTarget) guide.current?.close(); }}>
        <div className="modal-head">
          <h2 className="modal-title" id="guideTitle">Инструкция по запуску MCP Bridge Kit v6</h2>
          <button className="modal-close" aria-label="Закрыть" onClick={() => guide.current?.close()}>×</button>
        </div>
        <Guide />
      </dialog>
      <div role="status" className={toast ? "toast show" : "toast"}>{toast}</div>
    </div>
  );
}

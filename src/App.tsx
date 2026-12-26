import { Modules, SkillPicker } from "./Modules";
import { useEffect, useRef, useMemo, useState } from "react";
import { PROFILES, Options, Profile } from "./prompts/profiles";
import { DEFAULT_KIT_URL, buildPrompt, getSections } from "./prompts/build";
import { Lang } from "./prompts/shared";
import { Guide } from "./Info";

import { icons, ProfileIcon } from "./Icons";
import { Sculpture } from "./Sculpture";
import { Button } from "@openuidev/react-ui/Button";
import { Input } from "@openuidev/react-ui/Input";
import { TextArea } from "@openuidev/react-ui/TextArea";
import { ToggleGroup } from "@openuidev/react-ui/ToggleGroup";
import { ToggleItem } from "@openuidev/react-ui/ToggleItem";
import { Maximize2, Minimize2, FileText, ArrowUpRight } from "lucide-react";
import { Results } from "./Results";

const orderedProfiles = [...PROFILES].sort((a, b) => Number(b.id === "unity-ui") - Number(a.id === "unity-ui"));
const tabs = { profiles: "Профили", builder: "Конструктор", preview: "Промт" };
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
  if (text.trim().length < 3) return null;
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
    <ToggleGroup type="single" className="seg-group" value={value}
      onValueChange={next => { if (next) onChange(next as T); }}>
      {items.map(([v, label]) => <ToggleItem key={v} value={v}>{label}</ToggleItem>)}
    </ToggleGroup>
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

export default function App() {
  const [id, setId] = useState(() => load("pf-id", "unity-ui"));
  const [lang, setLang] = useState<Lang>(() => (load("pf-lang", "ru") === "en" ? "en" : "ru"));
  const [task, setTask] = useState(() => load("pf-task", ""));
  const [connection, setConnection] = useState(() => load("pf-connection", ""));
  const [search, setSearch] = useState("");
  function changeConnection(value: string) {
    setConnection(value);
    try {
      if (value.trim()) localStorage.setItem("pf-connection", value);
      else localStorage.removeItem("pf-connection");
    } catch {
      setToast("Браузер заблокировал изменение сохранённой строки");
    }
  }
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
  const [expanded, setExpanded] = useState(false);
  const [advanced, setAdvanced] = useState(false);
  const [connectEnabled, setConnectEnabled] = useState(() => load("pf-connect-enabled", connection ? "1" : "0") === "1");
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
  const query = search.trim().toLowerCase();
  const visible = orderedProfiles.filter(p => {
    const matchesArea = area === "all" || p.area === area || p.area === "both" || p.area === "all";
    return matchesArea && [p.name.ru, p.name.en, p.tagline.ru, ...p.keywords]
      .some(text => text.toLowerCase().includes(query));
  });
  const input = { profile, lang, options, task, connection: connectEnabled ? connection : "" };
  const sections = useMemo(() => getSections({ profile, options }), [profile, options]);
  const full = buildPrompt(input, sections);
  const hint = task === profile.example.ru || task === profile.example.en ? null : suggest(task);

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

  const previewRef = useRef<HTMLDivElement>(null);
  const guide = useRef<HTMLDialogElement>(null);
  const title = (p: Profile) => p.id === "blender" ? "Реализм Blender" : p.name.ru;
  const jumpTo = (index: number) => {
    const pane = previewRef.current;
    const target = pane?.querySelectorAll("strong")[index];
    if (pane && target) pane.scrollTop = index === 0 ? 0 : target.offsetTop - 20;
  };
  const choose = (p: Profile) => {
    setExpanded(false);
    setId(p.id);
    if (p !== profile) setAdvanced(false);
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
    <div className={expanded ? "app expanded" : "app"}>
      <header className="topbar">
        <div className="brand">
          <span className="brand-icon">{icons.logo}</span>
          <div><div className="brand-title">Мастерская промтов</div><span className="brand-sub">MCP Bridge Kit 6.1</span></div>
        </div>
        <div className="topbar-actions">
          <a className="kit-link" href={DEFAULT_KIT_URL} target="_blank" rel="noopener noreferrer" title="Скачать MCP Bridge Kit 6.1 · Filebin до 01.01.2027, 03:31 UTC" aria-label="Скачать MCP Bridge Kit 6.1">
            {icons.download}<span>Скачать MCP 6.1</span>
          </a>
          <Button className="tool-btn" onClick={saveSettings} title="Сохранить настройки в браузере" aria-label="Сохранить настройки">{icons.disk}<span>Сохранить</span></Button>
          <Button className="tool-btn" id="all" onClick={downloadAll} title="Скачать все профили на обоих языках" aria-label="Все промты">{icons.all}<span>Экспорт</span></Button>
          <Button className="tool-btn" aria-label="Инструкция" onClick={() => guide.current?.showModal()}>{icons.help}<span>Инструкция</span></Button>
          <div className="lang-switch" role="group" aria-label="Язык промта">
            {(["ru", "en"] as const).map(l => (
              <Button key={l} className={lang === l ? "lang-btn active" : "lang-btn"} aria-pressed={lang === l} onClick={() => setLang(l)}>{l.toUpperCase()}</Button>
            ))}
          </div>
        </div>
      </header>
      <main className="workspace" data-mobile-tab={tab}>
        <aside className="sidebar" aria-label="Профили">
          <div className="sidebar-head">
            <div className="sidebar-title-row">
              <span className="sidebar-title">Профили</span>
              <span className="sidebar-count">{visible.length} / {PROFILES.length}</span>
            </div>
            <div className="search-wrap">
              {icons.search}
              <Input className="search-input" type="search" value={search} onChange={e => setSearch(e.target.value)} placeholder="Поиск профиля..." aria-label="Поиск профиля" />
            </div>
            <div className="filter-pills" role="group" aria-label="Фильтр движка">
              {(["all", "blender", "unity"] as const).map(key => (
                <Button className={area === key ? "filter-pill active" : "filter-pill"} key={key} aria-pressed={area === key} onClick={() => setArea(key)}>{key === "all" ? "Все" : areas[key]}</Button>
              ))}
            </div>
          </div>
          <div className="profile-list">
            {!visible.length && <Button className="example-btn" onClick={() => { setSearch(""); setArea("all"); }}>Ничего не найдено · Сбросить</Button>}
            {visible.map(p => (
              <Button key={p.id} title={p.tagline.ru} className={profile === p ? "profile-item active" : "profile-item"} aria-pressed={profile === p} onClick={() => choose(p)}>
                <ProfileIcon id={p.id} />
                <span className="profile-item-left">
                  <span className="profile-item-name">{title(p)}</span>
                  <span className="profile-item-sub">{p.tagline.ru}</span>
                </span>
                {profile === p && <span className="active-dot" />}
              </Button>
            ))}
          </div>
        </aside>

        <section className="builder" aria-label="Конструктор">
          <div className="builder-scroll" key={profile.id}>
            <div className="profile-hero">
              <Sculpture variant={PROFILES.indexOf(profile)} />
              <div className="profile-hero-info">
                <div className="profile-kicker"><ProfileIcon id={profile.id} /> {areas[profile.area]}</div>
                <h1>{title(profile)}</h1>
                <p className="profile-hero-desc">{profile.tagline.ru}</p>
              </div>
            </div>
            <div className="section-block">
              <div className="section-head">
                <label className="section-label" htmlFor="task">Задача</label>
                <Button className="example-btn" onClick={() => setTask(profile.example[lang])}>{icons.example} Вставить пример</Button>
              </div>
              <div className="task-box">
                <TextArea id="task" className="task-textarea" value={task} onChange={e => setTask(e.target.value)} placeholder={"Например: " + profile.example[lang]} />
                <div className="task-footer">
                  <span>{task.length} симв.</span>
                  <Button className="clear-link" onClick={() => setTask("")}>Очистить</Button>
                </div>
              </div>
              {hint && hint !== profile && <Button className="example-btn" onClick={() => { setArea("all"); setSearch(""); choose(hint); }}>Подойдёт профиль «{title(hint)}» →</Button>}
            </div>
            <Results id={profile.id} options={options} update={setOptions} />
            <div className="section-block connection">
              <div className={connectEnabled ? "mcp-row enabled" : "mcp-row"}>
                <div className="mcp-left">
                  <div className="mcp-badge-icon">{icons.connect}</div>
                  <div>
                    <div className="mcp-title">MCP-CONNECT <span className="optional-tag">необязательно</span></div>
                    <p className="mcp-sub">{connectEnabled ? "Строка видна в промте и запоминается в этом браузере до удаления." : connection ? "Строка сохранена, но отключена для копирования" : "Подключить агента к редактору на вашем компьютере"}</p>
                  </div>
                </div>
                <Button className="switch" aria-label="MCP-CONNECT" role="switch" aria-checked={connectEnabled} onClick={() => {
                  save("pf-connect-enabled", connectEnabled ? "0" : "1");
                  setConnectEnabled(!connectEnabled);
                }}><span className="switch-thumb" /></Button>
              </div>
              {connectEnabled && <TextArea id="conn" aria-label="Строка подключения" rows={2} autoComplete="off" spellCheck={false} placeholder="MCP-CONNECT https://…" value={connection} onChange={e => changeConnection(e.target.value)} />}
              {connection && <Button className="clear-link" onClick={() => changeConnection("")}>Забыть</Button>}
            </div>
            <div className={advanced ? "advanced-card open" : "advanced-card"}>
              <Button className="advanced-trigger" aria-expanded={advanced} aria-controls="settings" onClick={() => setAdvanced(!advanced)}>
                <span className="advanced-trigger-left">{icons.settings} Настройки промта</span>
                {icons.chevron}
              </Button>
              <div className="advanced-body" id="settings" inert={!advanced}>
                <div className="advanced-inner">
                  <div className="advanced-grid">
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
                    <SkillPicker id={profile.id} options={options} set={set} />
                    {profile.id !== "audit" && <>
                      <label className="check"><input type="checkbox" checked={options.save} onChange={e => set("save", e.target.checked)} />Сохранять на диск</label>
                      <label className="check"><input type="checkbox" checked={options.paid} onChange={e => set("paid", e.target.checked)} />Платная генерация</label>
                      {options.save && <label className="full-row">Папка для экспорта<input className="field" placeholder="~/Downloads" value={options.outDir} onChange={e => set("outDir", e.target.value)} /></label>}
                    </>}
                    <details className="options-box">
                      <summary>Ссылка на архив MCP Bridge Kit</summary>
                      <input className="field" aria-label="Ссылка на архив" value={options.kitUrl} onChange={e => set("kitUrl", e.target.value)} />
                      <p className="mcp-sub">Filebin хранит архив 6.1 до 01.01.2027, 03:31 UTC. После этого приложите ZIP к чату или укажите свою ссылку.</p>
                    </details>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        <aside className="preview-col" aria-label="Предпросмотр">
          <div className="preview-topbar">
            <div className="preview-status"><FileText /> Промт</div>
            <span className="preview-meta">{full.length.toLocaleString("ru-RU")} симв.</span>
            <Button className="expand" aria-label={expanded ? "Свернуть" : "Развернуть"} onClick={() => setExpanded(!expanded)}>
              {expanded ? <Minimize2 /> : <Maximize2 />}
            </Button>
          </div>
          <div className="jump">
            <select aria-label="Перейти к разделу" value="" onChange={e => jumpTo(Number(e.target.value))}>
              <option value="" disabled>Перейти к разделу</option>
              <option value="0">{lang === "ru" ? "Роль" : "Role"}</option>
              {sections.map((s, i) => <option key={i} value={i + 1}>{s.title[lang]}</option>)}
              <option value={sections.length + 1}>{lang === "ru" ? "Моя задача" : "My task"}</option>
            </select>
            <Button onClick={() => jumpTo(sections.length + 1)}>К задаче <ArrowUpRight /></Button>
          </div>
          <div ref={previewRef} className="preview-body" key={profile.id + lang} tabIndex={0}>
            {full.split(/^(# (?:РОЛЬ|ROLE|\d+\. [^\n]+)|TASK:)$/gm).map((part, index) =>
              index % 2 ? <strong key={index}>{part}</strong> : part)}
          </div>
          <div className="preview-actions">
            <Button className="btn-primary" onClick={() => copy(full, "Промт скопирован")}>{icons.copy} Копировать промт</Button>
            <Button className="btn-dark" id="download" aria-label="Скачать .md" title="Скачать .md без строки подключения" onClick={() => download("prompt-" + profile.id + "-" + lang + ".md", buildPrompt({ ...input, connection: "" }, sections))}>{icons.download} .md</Button>
          </div>
        </aside>
      </main>
      <nav className="mobile-nav" aria-label="Разделы конструктора">
        {(["profiles", "builder", "preview"] as const).map(key => (
          <Button key={key} className={tab === key ? "mobile-tab active" : "mobile-tab"} aria-pressed={tab === key} onClick={() => setTab(key)}>
            {icons[key]}<span>{tabs[key]}</span>
            {key === "profiles" && <span className="mobile-badge">{PROFILES.length}</span>}
          </Button>
        ))}
      </nav>
      <dialog ref={guide} className="modal" aria-labelledby="guideTitle">
        <div className="modal-head">
          <h2 className="modal-title" id="guideTitle">Инструкция по запуску MCP Bridge Kit v6.1</h2>
          <Button className="modal-close" aria-label="Закрыть" onClick={() => guide.current?.close()}>{icons.close}</Button>
        </div>
        <a className="kit-link" href={DEFAULT_KIT_URL} target="_blank" rel="noopener noreferrer">{icons.download} Скачать MCP 6.1 · 1,2 МБ</a>
        <p className="mcp-sub">Filebin · до 01.01.2027, 03:31 UTC</p>
        <Guide />
      </dialog>
      <div role="status" className={toast ? "toast show" : "toast"}>{toast && <span className="toast-dot" />}{toast}</div>
    </div>
  );
}

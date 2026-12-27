import NewTask from "./NewTask";
import {migrateResults} from "./presets";
import {updatedProfiles as latest} from "./prompts/routing";
import {freedom, gameFields, gameValues} from "./prompts/direction";
import {multiEngine, variants} from "./prompts/editors";
import { Reference } from "./Reference";
import { Modules, SkillPicker, SkillSummary } from "./Modules";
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
import { Eye, House, Maximize2, Minimize2, FileText, ArrowUpRight } from "lucide-react";
import { examples } from "./examples";
import { skillsFor, choices } from "./prompts/modules";
import { Results } from "./Results";

declare const __KIT_DATA__: string;
declare const __AGENT_DATA__: string;
const kitData = __KIT_DATA__;
const agentData = __AGENT_DATA__;
const topics = [
  ["2D и иллюстрация", "pixel tiles atlas ink paper"],
  ["Предметы и конструкция", "cables exploded jewels clothlab slices product"],
  ["Миры и навигация", "terrain navmesh world city architecture"],
  ["Персонажи и движение", "animation character face ai"],
  ["Моделирование и стиль", "blender lookdev pipeline"],
  ["Свет, звук и кино", "boards weather vfx sound blender-video unity-video"],
  ["Игровые механики", "coop game inventory combat-system vehicle quests loop escape"],
  ["Интерфейс и код", "unity-ui unity-code locale webgame debug optimization audit"],
  ["Общие задачи", "universal master"],
].map(([name, ids]) => ({ name, items: PROFILES.filter(p => ids.split(" ").includes(p.id)).sort((a,b) => a.name.ru.localeCompare(b.name.ru, "ru")) }));
const tabs = { home: "Главная", profiles: "Профили", builder: "Конструктор", preview: "Промт" };
const areas = { all: "Универсальный", unity: "Unity", blender: "Blender", both: "Unity + Blender" };
function editorLabel(p: Profile) {
  if (p.id === "pipeline") return "Blender → Unity";
  return multiEngine.includes(p.id) ? "Unity / Blender / Оба" : areas[p.area];
}
function closeOutside(e: React.MouseEvent<HTMLDialogElement>) {
  const d=e.currentTarget, r=d.getBoundingClientRect();
  if (e.target === d && (e.clientX<r.left || e.clientX>r.right || e.clientY<r.top || e.clientY>r.bottom)) d.close();
}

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
  const example = PROFILES.find(p => [p.example.ru, p.example.en].some(t => t.toLowerCase() === text.trim()));
  if (example) return example;
  const unity = /unity|юнити/.test(text);
  const blender = /blender|блендер/.test(text);
  if (/игру|игра под ключ|make a game|game prototype/.test(text)) return PROFILES.find(p=>p.id==="game")!;
  if (!blender && /кодовым? зам|кодов.*замк|combination lock/.test(text)) return PROFILES.find(p => p.id === "escape")!;
  if (/скелет|skeleton|анимир|анимац.*персонаж|animate.*character/.test(text)) return PROFILES.find(p => p.id === "animation")!;
  let best: Profile | null = null;
  let score = 0;
  for (const p of PROFILES) {
    if (unity && !blender && p.area === "blender") continue;
    if (blender && !unity && p.area === "unity") continue;
    const hits = p.keywords.filter(k => (k.length > 2 ? text.includes(k) : text.split(/[^а-яёa-z]+/).includes(k)) && !["unity", "юнити", "blender", "блендер"].includes(k)).reduce((sum, k) => sum + 1 + Math.min(k.length, 12) / 15, 0);
    if (hits > score || (hits > 0 && hits === score && latest.has(p.id) && !latest.has(best?.id ?? ""))) {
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
    return saved.resultsVersion === 1 ? { ...saved, paid:false } : { ...migrateResults(saved), paid:false };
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
  const [simple,setSimple]=useState(true);
  const [tab, setTab] = useState("home");
  const [topic, setTopic] = useState("");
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
  const visible = PROFILES.filter(p => {
    const matchesArea = area === "both" ? p.area === "both" : area === "all" || p.area === area || p.area === "both" || p.area === "all";
    return (!topic || (topic === "latest" && latest.has(p.id)) || topics.some(g => g.name === topic && g.items.includes(p))) && matchesArea && [p.name.ru, p.name.en, p.tagline.ru, p.tagline.en, p.id, ...p.keywords, ...choices[p.id]?.flat() ?? []]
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
  const [sample, setSample] = useState<Profile | null>(null);
  const sampleDialog = useRef<HTMLDialogElement>(null);
  const [fromCatalog, setFromCatalog] = useState(false);
  const showExample = (p: Profile, catalog = false) => {
    setFromCatalog(catalog);
    sampleDialog.current?.querySelectorAll("details").forEach(d => d.open = false);
    setSample(p);
    sampleDialog.current?.showModal();
    if (sampleDialog.current) sampleDialog.current.scrollTop = 0;
  };
  const guide = useRef<HTMLDialogElement>(null);
  const [downloads, showDownloads] = useState(false);
  function openGuide(install:boolean) {
    showDownloads(install);
    guide.current?.showModal();
    if(guide.current) guide.current.scrollTop=0;
  }
  const title = (p: Profile) => p.id === "blender" ? "Реализм Blender" : p.name.ru;
  const jumpTo = (index: number) => {
    const pane = previewRef.current;
    const target = pane?.querySelectorAll("strong")[index];
    if (pane && target) pane.scrollTop = index === 0 ? 0 : target.offsetTop - 20;
  };
  const choose = (p: Profile, inferred?: Options["engine"]) => {
    if (multiEngine.includes(p.id)) {
      if (inferred) set("engine", inferred);
      else if (area === "unity" || area === "blender" || area === "both") set("engine", area);
    }
    setExpanded(false);
    setId(p.id);
    if (p !== profile) setAdvanced(false);
    setTab("builder");
  };
  const sampleOptions: Options = fromCatalog && sample && multiEngine.includes(sample.id) && area !== "all" ? {...options, engine: area as Options["engine"]} : options;
  const free = freedom(profile.id, options);
  const changeChoice = (key:string,value:string) => {
    const next = {...options.choices,[key]:value};
    if (key === "game:dimension" && !gameValues(gameFields[2],{...options,choices:next}).includes(next["game:camera"])) delete next["game:camera"];
    set("choices",next);
  };
  const saveSettings = () => {
    try {
      const snapshot = { ...options, resultsVersion: 1, paid: false, kitUrl: DEFAULT_KIT_URL };
      localStorage.setItem("pf-options-v1", JSON.stringify(snapshot));
      setToast("Настройки сохранены в этом браузере");
    } catch {
      setToast("Браузер запретил сохранение настроек");
    }
  };

  return (
    <div className={expanded ? "app expanded" : "app"}>
      <header className="topbar" data-profiles={!simple}>
        <div className="brand">
          <span className="brand-icon">{icons.logo}</span>
          <div><div className="brand-title">Мастерская промтов</div><span className="brand-sub">MCP Bridge Kit 11.2</span></div>
        </div>
        <div className="topbar-actions">
          <button className="kit-link" title="Скачать Studio или ZIP" aria-label="Скачать MCP 11.2" onClick={()=>openGuide(true)}>
            {icons.download}<span>Скачать MCP 11.2</span>
          </button>
          {!simple&&<button className="kit-link task-return" title="Вернуться к описанию задачи" onClick={()=>setSimple(true)}>← К задаче</button>}
          {!simple&&<><Button className="tool-btn" onClick={saveSettings} title="Сохранить настройки в браузере" aria-label="Сохранить настройки">{icons.disk}<span>Сохранить</span></Button>
          <Button className="tool-btn" id="all" onClick={downloadAll} title="Скачать все профили на обоих языках" aria-label="Все промты">{icons.all}<span>Экспорт</span></Button></>}
          <Button className="tool-btn" title="Как начать работу" aria-label="Инструкция" onClick={()=>openGuide(false)}>{icons.help}<span>Инструкция</span></Button>
          <div className="lang-switch" role="group" aria-label="Язык промта">
            {(["ru", "en"] as const).map(l => (
              <Button key={l} className={lang === l ? "lang-btn active" : "lang-btn"} aria-pressed={lang === l} onClick={() => setLang(l)}>{l.toUpperCase()}</Button>
            ))}
          </div>
        </div>
      </header>
      <div className="nt-scroll" hidden={!simple}>
        <NewTask en={lang==="en"} connected={!!connection.trim()} canRemember={!!connection.trim()} connection={connection} setConnection={changeConnection}
          manual={()=>{setSimple(false);setTab("home");setExpanded(false)}} archive={()=>{const a=document.createElement("a");a.href=agentData;a.download="mcp-agent-v11.2.zip";a.click()}}
          submit={async text=>{if(!await copyText(text))throw Error("Буфер обмена недоступен. Разрешите копирование в браузере.")}}/>
      </div>
      {!simple&&<><main className="workspace" data-mobile-tab={tab}>
        <aside className="sidebar" aria-label="Профили">
          <div className="sidebar-head">
            <div className="sidebar-title-row">
              <Button className="example-btn" onClick={() => {setTab("home"); setExpanded(false);}}><House/> Главная</Button>
              <span className="sidebar-count">{visible.length} / {PROFILES.length}</span>
            </div>
            <div className="search-wrap">
              {icons.search}
              <Input className="search-input" type="search" value={search} onChange={e => setSearch(e.target.value)} placeholder="Поиск профиля..." aria-label="Поиск профиля" />
            </div>
            <div className="filter-pills" role="group" aria-label="Фильтр движка">
              {(["all", "blender", "unity", "both"] as const).map(key => (
                <Button className={area === key ? "filter-pill active" : "filter-pill"} key={key} aria-pressed={area === key} onClick={() => setArea(key)}>{key === "all" ? "Все" : key === "both" ? "Оба" : areas[key]}</Button>
              ))}
            </div>
            <select className="topic-select" aria-label="Тема" value={topic} onChange={e => setTopic(e.target.value)}>
              <option value="">Все темы</option>
              <option value="latest">Обновлены в 6.3 · {latest.size}</option>
              {topics.map(g => <option key={g.name}>{g.name}</option>)}
            </select>
          </div>
          <div className="profile-list" key={topic + area + query}>
            {!visible.length && <Button className="example-btn" onClick={() => { setTopic(""); setSearch(""); setArea("all"); }}>Ничего не найдено · Сбросить</Button>}
            {topics.map(g => {
              const list = g.items.filter(p => visible.includes(p));
              return list.length ? <section key={g.name}><h3 className="topic-label">{g.name} · {list.length}</h3>{list.map(p => (
              <div className="catalog-row" key={p.id}><Button title={p.tagline.ru} className={profile === p ? "profile-item active" : "profile-item"} aria-pressed={profile === p} onClick={() => choose(p)}>
                <ProfileIcon id={p.id} />
                <span className="profile-item-left">
                  <span className="profile-item-name">{title(p)}</span>
                  <span className={"editor-mark " + p.area}>{editorLabel(p)}</span>
                </span>
                {profile === p && <span className="active-dot" />}
              </Button>
              <button className="inspect" title="Посмотреть пример" aria-label={"Пример · " + title(p)} onClick={() => showExample(p,true)}><Eye/></button></div>
            ))}</section> : null;
            })}
          </div>
        </aside>
        {tab === "home" ? <section className="home">
          <div className="welcome">
            <Sculpture variant={3}/>
            <span className="profile-kicker">Unity / Blender</span>
            <h1>Что создадим?</h1>
            <p>Выбери профиль, настрой результат и скопируй готовый промт.</p>
            <div className="shortcuts">{["game","animation","blender","unity-ui"].map(key => {
              const p=PROFILES.find(item=>item.id===key)!;
              return <button key={key} onClick={() => choose(p, "auto")}><ProfileIcon id={key}/>{title(p)}</button>;
            })}</div>
          </div>
          <div className="home-heading"><h2>Выбрать по теме</h2>
            <Button className="example-btn" aria-pressed={topic === "latest"} onClick={() => {
              setArea("all"); setSearch(""); setTopic(topic === "latest" ? "" : "latest");
              if (matchMedia("(max-width:960px)").matches) setTab("profiles");
            }}>{topic === "latest" ? "Все профили" : "Обновлены в 6.3 · " + latest.size}</Button><Button className="example-btn" onClick={() => choose(profile,options.engine)}>Открыть · {title(profile)} →</Button></div>
          <div className="themes">{topics.map(g => <Button key={g.name} aria-pressed={topic === g.name} onClick={() => {setArea("all"); setSearch(""); setTopic(topic === g.name ? "" : g.name); if (matchMedia("(max-width:960px)").matches) setTab("profiles");}}>
            <span><ProfileIcon id={g.items[0].id}/>{g.items.length}</span>
            <strong>{g.name}</strong><small>{g.items.slice(0,3).map(title).join(" · ")}</small>
          </Button>)}</div>
        </section> : <>

        <section className="builder" aria-label="Конструктор">
          <div className="builder-scroll" key={profile.id}>
            <div className="profile-hero">
              <Sculpture variant={PROFILES.indexOf(profile)} />
              <div className="profile-hero-info">
                <div className="profile-kicker"><ProfileIcon id={profile.id} /> {multiEngine.includes(profile.id) && options.engine !== "auto" ? areas[options.engine] : editorLabel(profile)}</div>
                <h1>{title(profile)}</h1>
                <p className="profile-hero-desc">{profile.tagline.ru}</p>
              </div>
            </div>
            <div className="section-block">
              <div className="section-head">
                <label className="section-label" htmlFor="task">Задача</label>
                <Button className="example-btn" onClick={() => showExample(profile)}><Eye/> Пример задачи</Button>
              </div>
              <div className="task-box">
                <TextArea id="task" className="task-textarea" value={task} onChange={e => setTask(e.target.value)} placeholder={"Например: " + profile.example[lang]} />
                <div className="task-footer">
                  <span>{task.length} симв.</span>
                  <Button className="clear-link" onClick={() => setTask("")}>Очистить</Button>
                </div>
              </div>
              {hint && hint !== profile && <Button className="example-btn" onClick={() => { setArea("all"); setTopic(""); setSearch(""); choose(hint); }}>Подойдёт профиль «{title(hint)}» →</Button>}
            </div>
            {multiEngine.includes(profile.id) && <section className="engine-choice">
              <h2>Где выполнять задачу</h2>
              <Seg<Options["engine"]> value={options.engine} onChange={v => set("engine",v)} items={[["auto","Авто"],["unity","Unity"],["blender","Blender"],["both","Оба"]]}/>
              <p className="mode-note">{options.engine === "both" ?
                (variants[profile.id] || profile.id === "animation" ? "Ассеты в Blender → сборка и проверка в Unity." : "Работа и проверка в каждом редакторе.") :
                options.engine === "auto" ? (variants[profile.id] ? "По умолчанию используется Unity." : "Агент выберет редактор по задаче.") :
                profile.id === "game" && options.engine === "blender" ? "Интерактивный прототип во вьюпорте Blender с управлением через Python." : "Только " + areas[options.engine] + "."}</p>
            </section>}
            {profile.id === "game" && <section className="section-block control-box">
              <div className="section-head"><h2>Параметры игры</h2>
                <button className="example-btn" onClick={()=>set("choices",Object.fromEntries(Object.entries(options.choices).filter(([k])=>!k.startsWith("game:"))))}>Сбросить</button>
              </div>
              <Seg value={options.choices["game:dimension"] || "auto"} onChange={v=>changeChoice("game:dimension",v)} items={[["auto","Авто"],["2D","2D"],["2.5D","2.5D"],["3D","3D"]]}/>
              <div className="game-grid">{gameFields.slice(1).map(field=>{
                const key="game:"+field[0], values=gameValues(field,options);
                return values.length ? <label key={key}>{field[1]}
                  <select value={values.includes(options.choices[key]) ? options.choices[key] : ""} onChange={e=>changeChoice(key,e.target.value)}>
                    <option value="">По задаче</option>
                    {values.map(v=><option key={v} value={v}>{v.split("|")[0]}</option>)}
                  </select>
                </label> : null;
              })}</div>
            </section>}
            <Results id={profile.id} options={options} update={setOptions} />
            <SkillSummary id={profile.id} options={options}/>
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
                    <label className="freedom-option">
                      <input type="checkbox" checked={free} onChange={e=>changeChoice("freedom:"+profile.id,e.target.checked?"free":"")}/>
                      <span>Свобода действий <small className="optional-tag">необязательно</small>
                        <span className="mode-note">Агент сам выберет способ работы и любые доступные скиллы в рамках задачи.</span>
                      </span>
                    </label>
                    <Modules update={setOptions} id={profile.id} options={options} set={set} />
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
                      <summary>Архив для агента</summary>
                      <input className="field" aria-label="Ссылка на архив" value={options.kitUrl} onChange={e => set("kitUrl", e.target.value)} />
                      <p className="mcp-sub">Ссылка Filebin действует до 01.01.2027, 11:00 UTC. Если агент не может скачать ZIP, приложи его к чату.</p>
                      <a className="kit-link" href={agentData} download="mcp-agent-v11.2.zip">{icons.download} ZIP для агента 11.2</a>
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
        </>}
      </main>
      <nav className="mobile-nav" aria-label="Разделы конструктора">
        {(["home", "profiles", "builder", "preview"] as const).map(key => (
          <Button key={key} className={tab === key ? "mobile-tab active" : "mobile-tab"} aria-pressed={tab === key} onClick={() => {setExpanded(false); setTab(key);}}>
            {key === "home" ? <House/> : icons[key]}<span>{tabs[key]}</span>
            {key === "profiles" && <span className="mobile-badge">{PROFILES.length}</span>}
          </Button>
        ))}
      </nav></>}
      <dialog onClick={closeOutside} className="sample-dialog" ref={sampleDialog} aria-labelledby="sample-title">
        <div className="modal-head">
          <span className="profile-kicker">{sample ? editorLabel(sample) : "Пример профиля"}</span>
          <button className="modal-close" aria-label="Закрыть пример" onClick={() => sampleDialog.current?.close()}>Закрыть {icons.close}</button>
        </div>
        {sample && <>
          <div className="sample-banner">
            <Sculpture variant={PROFILES.indexOf(sample)}/>
            <h2 id="sample-title">{title(sample)}</h2>
            <p>{sample.tagline.ru}</p>
          </div>
          <Reference key={sample.id} id={sample.id} engine={multiEngine.includes(sample.id) ? sampleOptions.engine : undefined}/>
          <h3>Пример задачи · {lang.toUpperCase()}</h3>
          <blockquote>{sample.example[lang]}</blockquote>
          {choices[sample.id]?.length > 0 && <><h3>Доступные режимы</h3>
            <div className="chips-wrap">{choices[sample.id].map(([key,label]) => <span className="module-chip" key={key}>{label}</span>)}</div></>}
          {skillsFor(sample.id, sampleOptions).some(name => examples[name]) && <><h3>Что умеют подключённые скиллы</h3>
            {skillsFor(sample.id, sampleOptions).filter(name => examples[name]).map(name => <details className="skill-help" key={name}>
              <summary>{examples[name][0]}</summary><code>{name}</code><p>{examples[name][1]}</p><Reference id={name} exclude={sample.id}/>
            </details>)}</>}
          <div className="sample-actions">
            <button className="example-btn" onClick={() => {choose(sample, sampleOptions.engine); sampleDialog.current?.close();}}>Открыть профиль</button>
            <button className="begin" onClick={() => {choose(sample, sampleOptions.engine); setTask(sample.example[lang]); sampleDialog.current?.close();}}>{task.trim() ? "Заменить задачу примером" : "Вставить пример"}</button>
          </div>
        </>}
      </dialog>
      <dialog onClick={closeOutside} ref={guide} className="modal" aria-labelledby="guideTitle">
        <div className="modal-head">
          <h2 className="modal-title" id="guideTitle">{downloads?"Скачать Bridge Studio и MCP":"Как запустить задачу"}</h2>
          <Button className="modal-close" aria-label="Закрыть" onClick={() => guide.current?.close()}>{icons.close}</Button>
        </div>
        <div className="guide-tabs">
          <button aria-pressed={!downloads} onClick={()=>openGuide(false)}>Инструкция</button>
          <button aria-pressed={downloads} onClick={()=>openGuide(true)}>Скачать</button>
        </div>
        {downloads?<div className="kit-options">
          <a className="kit-link" href="https://github.com/MarkusFarfall/rew/releases/tag/studio-v5.2.4" target="_blank" rel="noopener noreferrer">{icons.download} Bridge Studio · Windows x64</a>
          <p className="mcp-sub">Приложение с генератором промтов, проектами и обменом файлами. Выбери Setup или распакуй Portable и открой Bridge Studio.exe. Для скачивания нужен доступ к репозиторию на GitHub. Комплект со START.bat ниже работает отдельно.</p>
          <a className="kit-link" href={agentData} download="mcp-agent-v11.2.zip">{icons.download} Для агента · 11.2</a>
          <p className="mcp-sub">Клиент Python и 120 скиллов. Приложи к чату, если агент не может скачать архив по ссылке из промта. Filebin до 01.01.2027, 11:00 UTC.</p>
          <a className="kit-link" href={kitData} download="mcp-bridge-kit-v11.2.zip">{icons.download} Для ПК · Windows</a>
          <p className="mcp-sub">Полный комплект со START.bat. Для сохранения прогресса между чатами распакуй 11.2 в новую папку, останови старый мост и запусти новый START.bat. Рядом со START.bat появятся папка exchange и журнал projects.sqlite3. Они доступны агентам с токеном. Для продолжения в новом чате укажи ID проекта и актуальное подключение.</p>
        </div>:<Guide />}
      </dialog>
      <div role="status" className={toast ? "toast show" : "toast"}>{toast && <span className="toast-dot" />}{toast}</div>
    </div>
  );
}

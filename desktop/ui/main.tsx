import {RecoveryBoundary} from "./RecoveryBoundary";
import {preferences as storage} from "./preferences";
import { CriticHint, CriticSettings, useCriticDefaults, type CriticTarget } from "./CriticDefaults";
import { ApiContext } from "../../src/ApiRoute";
import { ApiSettings, useAccounts } from "./ApiSettings";
import { WebDesk } from "./WebDesk"
import {ExecutorPanel} from "./ExecutorPanel"
import {WebProject,type Project} from "./WebProject"
import {Attachments} from "./Attachments"
import { useEffect, useState, useRef, lazy, Suspense, memo } from "react";
import { createRoot } from "react-dom/client";
import {
  PanelLeft,
  Globe,
  LayoutDashboard,
  FolderOpen,
  Layers3,
  SlidersHorizontal,
  Activity,
  Sparkles,
  Library,
  PlugZap,
  Power,
  ArrowUpRight,
  Copy,
  RefreshCw,
  ShieldCheck,
  Check,
  ArrowRight,
  Monitor,
  Link2,
  Info,
  Orbit,
  ExternalLink,
} from "lucide-react";
import NewTask from "../../src/NewTask";
import { TaskSource } from "../../src/tasks";
import { call, Status, stamp } from "./api";
import { LibraryPage, Preferences } from "./panels";
import "./style.css";
import "./workspace.css";
import "./studio.css";
import "./usability.css";
import "./navigation.css";
import { Alerts, AgentStatus } from "./Alerts";
import { Desk, useTasks } from "./Desk";
import Dialog from "./Dialog";
import { Updates } from "./Updates";
import { MessageCircle, Search, CornerDownLeft, X } from "lucide-react";

const Builder = lazy(() => import("./builder"));
import "./focus.css";
const pages = [
  ["Обзор", LayoutDashboard],
  ["Мои работы", Layers3],
  ["Файлы", FolderOpen],
  ["Запросы", Activity],
  ["Новая задача", Sparkles],
  ["Скиллы", Library],
  ["Настройки", SlidersHorizontal],
  ["Диалог", MessageCircle],
  ["Web-проекты", Globe],
] as const;
const preferences = [["connect","Подключение"],["app","Хранение и вид"],["api","API и модели"],["critic","Критик"],["alerts","Уведомления"],["updates","Обновления"]] as const;
function QuickJump({tasks,visit,configure,open}:{
  tasks:ReturnType<typeof useTasks>["tasks"],visit:(page:number)=>void,
  configure:(pref:string)=>void,open:(id:string)=>void
}){
  const modal=useRef<HTMLDialogElement>(null);
  const [shown,setShown]=useState(false);
  const [query,setQuery]=useState("");
  const [index,highlight]=useState(0);
  const show=()=>{
    if(document.querySelector("dialog[open],.backdrop,[aria-modal=true]"))return;
    setQuery("");highlight(0);setShown(true);
    modal.current?.showModal();
    modal.current?.querySelector("input")?.focus();
  };
  useEffect(()=>{
    function shortcut(e:KeyboardEvent){
      if((e.ctrlKey||e.metaKey)&&!e.altKey&&e.code==="KeyK"){
        e.preventDefault();
        if(modal.current?.open)modal.current.close();
        else show();
      }
    }
    document.addEventListener("keydown",shortcut);
    return ()=>document.removeEventListener("keydown",shortcut);
  },[]);
  const q=query.trim().toLocaleLowerCase();
  const results=shown?[
    ...tasks.map(t=>({title:t.title||t.project,category:"Диалог",Icon:MessageCircle,run:()=>open(t.project),keywords:t.project})),
    ...pages.map(([title,Icon],i)=>({title,category:"Раздел",Icon,run:()=>visit(i),keywords:""})),
    ...preferences.map(([key,title])=>({title,category:"Настройки",Icon:SlidersHorizontal,run:()=>configure(key),keywords:key}))
  ].filter(item=>(item.title+" "+item.keywords+" "+item.category).toLocaleLowerCase().includes(q))
   .filter((item,i)=>q||item.category!=="Диалог"||i<4).slice(0,60):[];
  const active=Math.max(0,Math.min(index,results.length-1));
  useEffect(()=>{if(shown)modal.current?.querySelector('[aria-selected=true]')?.scrollIntoView({block:"nearest"})},[shown,active,query]);
  function pick(i:number){
    if(!results[i])return;
    modal.current?.close();
    results[i].run();
  }
  return <>
    <button className="jump-button" aria-label="Быстрый поиск" title="Поиск задач, разделов и настроек · Ctrl+K" onClick={show}>
      <Search/><span>Поиск</span><kbd>Ctrl K</kbd>
    </button>
    <dialog className="quick-jump" aria-label="Быстрый переход" ref={modal}
      onClose={()=>setShown(false)} onClick={e=>{if(e.target===modal.current)modal.current.close()}}
      onKeyDown={e=>{
        e.stopPropagation();
        if(e.key==="Enter" && e.target instanceof HTMLInputElement){e.preventDefault();pick(active)}
        if(["ArrowDown","ArrowUp"].includes(e.key)&&results.length){
          e.preventDefault();highlight((active+(e.key==="ArrowDown"?1:-1)+results.length)%results.length);
        }
      }}>
      <div className="jump-head"><Search/>
        <input role="combobox" aria-label="Найти в Studio" aria-expanded={shown} aria-controls="jump-items"
          aria-activedescendant={results.length?"jump-"+active:undefined}
          placeholder="Задача, раздел или настройка" value={query}
          onChange={e=>{setQuery(e.target.value);highlight(0)}}/>
        <button onClick={()=>modal.current?.close()} aria-label="Закрыть поиск"><X/></button>
      </div>
      <div id="jump-items" role="listbox" aria-label="Результаты">
        {!results.length&&<p>Совпадений нет. Попробуйте часть названия.</p>}
        {results.map(({Icon,title,category},i)=><button key={i} role="option" tabIndex={-1} id={"jump-"+i}
          aria-selected={i===active} onClick={()=>pick(i)}><Icon/><b>{title}</b><span>{category}</span></button>)}
      </div>
      <div className="jump-help">↑ ↓ Выбрать <CornerDownLeft/> Открыть <span>Esc · Закрыть</span></div>
    </dialog>
  </>;
}

const Wave = memo(function Wave({ on }: { on: boolean }) {
  return (
    <svg
      className={"wave " + (on ? "live" : "")}
      viewBox="0 0 640 244"
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="tint">
          <stop stopColor="#7553f5" stopOpacity="0" />
          <stop offset=".37" stopColor="#7958ed" />
          <stop offset=".63" stopColor="#c4adff" />
          <stop offset="1" stopColor="#6d8dff" />
        </linearGradient>
        <radialGradient id="halo">
          <stop stopColor="#a488ff" stopOpacity=".48" />
          <stop offset="1" stopColor="#705bfa" stopOpacity="0" />
        </radialGradient>
      </defs>
      <ellipse cx="402" cy="127" rx="205" ry="180" fill="url(#halo)" />
      {Array.from({ length: 48 }, (_, i) => (
        <path
          key={i}
          d={`M0 ${100 + i * 3} C180 ${365 - i * 6} 212 ${-100 + i * 8} 380 ${109 + i * 0.6} S556 ${234 - i * 6} 680 ${38 + i * 4}`}
          stroke="url(#tint)"
          strokeWidth={i % 9 === 0 ? 1.4 : 0.75}
          opacity={0.3 + Math.sin(i / 15) * 0.63}
          fill="none"
        />
      ))}
      <g transform="translate(390 121)">
        <circle
          r="71"
          fill="#14132b"
          opacity=".42"
          stroke="#c3bcff"
          strokeOpacity=".42"
        />
        <circle r="57" fill="#1b1935" stroke="#ded7ff" strokeOpacity=".7" />
        <g className="orbit">
          <circle
            r="81"
            stroke="#ddd3ff"
            strokeDasharray="1 9"
            opacity=".7"
            fill="none"
          />
          <circle cx="81" r="4" fill="white" />
          <circle cx="-71" r="3" fill="#c6b6ff" />
        </g>
        <g transform="rotate(-32)" fill="none" strokeWidth="8">
          <rect
            x="-32"
            y="-17"
            width="43"
            height="34"
            rx="16"
            stroke="#9272ff"
          />
          <rect
            x="-10"
            y="-17"
            width="43"
            height="34"
            rx="16"
            stroke="#e0dcff"
          />
        </g>
      </g>
    </svg>
  );
});
function Editor({ name, s }: { name: string; s: Status }) {
  const e = s.editors[name.toLowerCase()],
    ok = e?.status === "ready",
    blend = name === "Blender";
  return (
    <div className="editor card">
      <div className={"editoricon " + (blend ? "orange" : "white")}>
        {name==="Babylon" ? <b>B.js</b> : blend ? (
          <Orbit size={31} />
        ) : (
          <svg
            width="30"
            height="30"
            viewBox="0 0 30 30"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.3"
            strokeLinejoin="round"
          >
            <path d="M15 2 27 9v13l-12 7-12-7V9Z M3 9l12 7 12-7M15 16v13" />
            <path d="M10 6l5 3 5-3M8 24v-6l-5-3M22 24v-6l5-3" />
          </svg>
        )}
      </div>
      <div>
        <h3>{name}</h3>
        <span>
          {!s.active
            ? "После запуска моста"
            : !e
              ? s.checking
                ? "Проверяем сцену…"
                : "Ожидание запуска"
              : ok
                ? name==="Babylon" ? (e.connector?"Connector · ":"") + (e.scene || "Сцена") + " · " + (s.babylonMode==="read"?"Просмотр":"Редактирование") + (e.saveRequest==="pending"?" · Подтвердите сохранение в Editor":e.saveRequest==="written_preview_pending"?" · Сцена записана, обновляется превью":"") : e.count + " инструментов"
                : name==="Babylon" ? (s.options.babylon_project?"Откройте выбранный проект с плагином Studio":"Проверьте AI Assistant и перезапустите мост") : e.status === "plugin"
                  ? "Проверьте плагин в редакторе"
                  : "Сервер не отвечает"}
        </span>
      </div>
      <div className={"pill " + (ok && s.active ? "green" : "")}>
        <i />
        {!s.active
          ? "Ожидание"
          : ok
            ? "Готов"
            : s.checking
              ? "Проверка"
              : "Нет связи"}
      </div>
    </div>
  );
}
function App() {
  const [web,setWeb]=useState<Project>()
  const [webMode,chooseWeb]=useState(false)
  const [compact,collapse]=useState(()=>storage.getItem("studio.compact")==="1")
  function go(next:number){
    if(next===4){chooseWeb(false);setManual(false)}
    navigate(next)
  }
  const desk = useTasks();
  const [focus, focusTask] = useState("");
  const [jump, setJump] = useState({revision:0, tab:"Диалог"});
  const opened=useRef(0);
  const content=useRef<HTMLElement>(null);
  function openAlert(id:string,kind=""){
    if(!id){ if(kind==="lost")go(0); else settings("alerts"); return }
    setJump(j=>({revision:j.revision+1,tab:kind.startsWith("critic_")?"Критик":kind==="image"?"Превью":"Диалог"}));
    focusTask(id);go(7);
  }
  const [manual, setManual] = useState(false);
  const [source, link] = useState<TaskSource>();
  const [s, set] = useState<Status>(),
    [page, navigate] = useState(0),
    [pref, setPref] = useState("connect"),
    [msg, notify] = useState(""),
    [busy, setBusy] = useState(false),
    [error, fail] = useState(""),
    [confirm, setConfirm] = useState(""),
    [theme, setTheme] = useState(storage.getItem("theme") || "dark");
  const timer = useRef<number>(0);
  function say(text: string) {
    notify(text);
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => notify(""), 4200);
  }
  const polling=useRef(false);
  async function update() {
    if(polling.current)return;
    polling.current=true;
    try {
      const info=await call<Status>("status");
      if(typeof info?.address!=="string" || !info.options || !info.editors ||
         !Array.isArray(info.events) || Object.values(info.editors).some(e=>!e || typeof e.status!=="string"))
        throw Error("Получен неполный статус моста. Повторяем проверку…");
      set(info);
      const target=info.monitor?.target;
      if(target && target.id!==opened.current){
        opened.current=target.id;
        openAlert(target.task,target.kind);
        void call("alarm_ack",{id:target.id}).catch(()=>{});
      }
      fail("");
    } catch (e) {
      fail(String(e));
    } finally {polling.current=false}
  }
  useEffect(() => {
    update();
    let n = 0;
    const t = setInterval(() => {
      if (!document.hidden) {
        update();
        if (++n % 20 === 0) call("refresh").catch(() => {});
      }
    }, 2500);
    window.addEventListener("focus",update);
    return () => {clearInterval(t);window.removeEventListener("focus",update)};
  }, []);
  useEffect(() => {if(page!==7 && jump.tab!=="Диалог")setJump(j=>({...j,tab:"Диалог"}))},[page]);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    storage.setItem("theme", theme);
  }, [theme]);
  useEffect(() => {
    document.querySelector("main")?.scrollTo(0, 0);
  }, [page, pref]);
  const api=useAccounts(page===6 && pref==="api");
  const criticDefaults=useCriticDefaults(api.state);
  const [criticTarget,trackCritic]=useState<CriticTarget|"new">();
  function criticSettings(target:CriticTarget|"new"){
    trackCritic(target);
    settings("critic");
  }
  useEffect(()=>{if(page!==6)trackCritic(undefined)},[page]);
  useEffect(()=>{content.current?.scrollTo(0,0)},[page,pref,manual]);
  function settings(group: string) {
    setPref(group);
    go(6);
  }
  async function perform(action: string, params = {}, success = "") {
    setBusy(true);
    setConfirm("");
    try {
      await call(action, params);
      if (success) say(success);
      await update();
    } catch (e) {
      say(String(e));
    } finally {
      setBusy(false);
    }
  }
  if (!s)
    return (
      <div className="loading">
        <Link2 />
        {error || "Открываем Bridge Studio…"}
      </div>
    );
  const ready = !!s.address && s.active,
    local = s.address.startsWith("http://127."),
    external = s.legacy,
    online = Object.values(s.editors).filter(
      (e) => e.status === "ready",
    ).length;
  const title = !s.active
    ? "Запустите мост"
    : !ready
      ? "Подключаемся…"
      : local
        ? "Локальный режим"
        : online
          ? (s.tunnelPending?"Проверяем внешний доступ":"Мост работает")
          : "Ожидание редактора";
  const hint = !s.active
    ? "Соедините агента с Blender и Unity, чтобы он мог работать в открытых редакторах."
    : !ready
      ? "Проверяем серверы и получаем адрес подключения."
      : s.tunnelPending
        ? "Локальный мост работает. Дождитесь ответа Cloudflare перед отправкой задания. Если адрес недоступен, нажмите «Проверить»."
      : local
        ? "Подключение доступно только на этом компьютере."
        : online
          ? "Создайте задачу. Studio добавит подключение в текст для агента."
          : "Запустите редактор с плагином MCP и обновите проверку.";
  const nav = (i: number) => {
    const [label, Icon] = pages[i];
    return (
      <button
        key={i}
        title={label}
        aria-label={label} data-short={["Обзор","Работы","Файлы","Запросы","Создать","Скиллы","Настройки","Диалог","Web"][i]}
        aria-current={page === i ? "page" : undefined}
        className={page === i ? "active" : ""}
        onClick={() => go(i)}
      >
        <Icon />
        <span className="nav-label">{label}</span>
        {i === 7 && desk.unread.length > 0 && (
          <b className="count">{desk.unread.length}</b>
        )}
      </button>
    );
  };
  const copy = () => perform("copy", {}, "Подключение скопировано");
  return (
    <ApiContext.Provider value={{state:api.state,open:()=>settings("api")}}>
      <aside data-compact={compact}>
        <div className="brand">
          <div className="brandmark">
            <Link2 />
          </div>
          <span>Bridge Studio</span>
        </div>
        <small>Рабочее место</small>
        {[4, 0, 7, 1].map(nav)}
        <small>Инструменты</small>
        {[8, 2, 3, 5].map(nav)}
        <div className="flex" />
        {nav(6)}
        <div className="version" title={"Bridge Studio 7.4.0 · MCP "+(external ? s.version : "12.26")}>
          <i className={ready ? "lit" : ""} />
          MCP Bridge {external ? s.version : "12.26"}
          <span>v7.4.0</span>
        </div>
      </aside>
      <main ref={content} data-screen={page} className={page===7?"chat-page":page===6?"preferences-page":page===4?"compose-page":""}>
        <header>
          <button className="toggle-side" title={compact?"Развернуть меню":"Свернуть меню"} aria-label={compact?"Развернуть меню":"Свернуть меню"} onClick={()=>{collapse(!compact);storage.setItem("studio.compact",compact?"0":"1")}}><PanelLeft/></button>
          <h1>{pages[page][0]}</h1>
          <QuickJump tasks={desk.tasks} visit={go} configure={settings} open={openAlert}/>
          {external && (
            <span className="external">
              <ExternalLink />
              Внешний мост
            </span>
          )}
          {page !== 0 && (s.active ? (
            <button className="bridge-state" onClick={()=>go(0)} title="Перейти к обзору подключения">
              <i className={ready ? "lit" : ""}/>
              {ready ? local ? "На этом ПК" : "Мост активен" : "Подключаемся…"}
            </button>
          ) : !external && (
            <button disabled={busy} onClick={()=>perform("start")}><PlugZap/>Запустить мост</button>
          ))}
          {s.active && <button
            disabled={busy || s.checking}
            onClick={() => perform("refresh", {}, "Проверяем редакторы")}
            title="Повторно проверить состояние редакторов"
          >
            <RefreshCw className={s.checking ? "spin" : ""} />
            {page===0 && "Проверить"}
          </button>}
          {s.active && !external && (
            <button
              className="power"
              title="Остановить мост"
              disabled={busy}
              onClick={() => setConfirm("stop")}
            >
              <Power />
            </button>
          )}
        </header>
        <RecoveryBoundary resetKey={page+":"+pref} area={pages[page][0] as string}>
        {page===6 && <nav className="pref-switch" aria-label="Раздел настроек">
          {preferences.map(([key,title])=>
            <button key={key} aria-pressed={pref===key} onClick={()=>setPref(key)}>{title}</button>)}
        </nav>}
        <Updates running={!!s.active || !!s.legacy} settings={page===6 && pref==="updates"} />
        {!!s.monitor?.detached?.length && <div className="agent-line attention" role="status">
          <span><strong>{s.monitor.detached.join(", ")} · Запросы вне истории</strong> Если агент продолжает прежнюю работу, попросите его восстановить сессию перед правками.</span>
        </div>}
        {page===6 ? <div className="alert-view" hidden={pref!=="alerts"}><Alerts model={desk} feed={s.monitor} open={openAlert}/></div> :
          page!==7 && <AgentStatus compact={page!==0} feed={s.monitor} open={openAlert} settings={()=>settings("alerts")}/>}
        {s.storageError && <p className="warn">{s.storageError} <button onClick={()=>settings("app")}>Хранение</button></p>}
        {error && <p className="warn">{error}</p>}
        {page === 0 ? (
          <section>
            <div className="hero">
              <Wave on={ready} />
              <div className="heroinner">
                <div className={"tag " + (ready ? "green" : "")}>
                  <i />
                  {ready
                    ? local
                      ? "На этом ПК"
                      : s.tunnelPending ? "Cloudflare · проверяем адрес" : "Подключение активно"
                    : s.active
                      ? "Запускается"
                      : "Мост выключен"}
                </div>
                <h2>{title}</h2>
                <p>{hint}</p>
                <div className="line">
                  <button
                    className="primary"
                    disabled={busy || (s.active && !ready)}
                    onClick={s.active ? () => go(4) : () => perform("start")}
                  >
                    {ready ? <Sparkles /> : <PlugZap />}
                    {ready
                      ? "Новая задача"
                      : s.active
                        ? "Подождите…"
                        : "Запустить мост"}
                  </button>
                  {!s.active && (
                    <button className="glass" onClick={() => settings("connect")}>
                      <SlidersHorizontal />
                      {s.options.tunnel === "none"
                        ? "Только на ПК"
                        : "Через интернет"}
                    </button>
                  )}
                  {ready && (
                    <button className="glass" onClick={copy}>
                      <Copy />
                      Скопировать подключение
                    </button>
                  )}
                </div>
              </div>
            </div>
            {external && (
              <div className="notice">
                <Info />
                Мост уже запущен отдельно. Чтобы управлять им здесь, закройте
                старое окно запуска.
              </div>
            )}
            <div className="heading">
              <h2>Редакторы</h2>
              <span>
                {s.active
                  ? online + (s.babylonMode && s.babylonMode!=="off" ? " из 3 подключено" : " из 2 подключено")
                  : "Достаточно одного редактора"}
              </span>
            </div>
            <div className="grid">
              <Editor s={s} name="Blender" />
              <Editor s={s} name="Unity" />
              {s.babylonMode && s.babylonMode!=="off" && <Editor s={s} name="Babylon"/>}
            </div>
            <Desk
              model={desk}
              open={(id) => {
                focusTask(id);
                go(7);
              }}
            />
            <div className="grid lower">
              <div>
                <div className="heading">
                  <h2>Быстрый доступ</h2>
                </div>
                <div className="card shortcuts">
                  {[
                    [4, "Новая задача", "Описать результат своими словами"],
                    [2, "Обмен файлами", "Передать ассеты или референсы"],
                    [1, "Мои работы", "Вернуться к сохранённому этапу"],
                  ].map(([n, a, b]) => {
                    const Icon = pages[Number(n)][1];
                    return (
                      <button key={n} onClick={() => go(Number(n))}>
                        <Icon />
                        <div>
                          <strong>{a}</strong>
                          <span>{b}</span>
                        </div>
                        <ArrowUpRight />
                      </button>
                    );
                  })}
                </div>
              </div>
              <div>
                <div className="heading">
                  <h2>{s.events.length ? "Активность" : "Первый запуск"}</h2>
                  <button className="link" onClick={() => go(3)}>
                    Все события <ArrowRight />
                  </button>
                </div>
                <div className="card events">
                  {s.events.length ? (
                    s.events.slice(0, 4).map((e, i) => (
                      <div key={i}>
                        <Check />
                        <span>{e.text}</span>
                        <time>{stamp(e.at)}</time>
                      </div>
                    ))
                  ) : (
                    <ol className="steps">
                      <li>Откройте Blender или Unity с плагином MCP.</li>
                      <li>Запустите мост и дождитесь отметки «Готов».</li>
                      <li>
                        Скопируйте задание и отправьте его агенту вместе с ZIP из
                        раздела «Скиллы».
                      </li>
                    </ol>
                  )}
                </div>
              </div>
            </div>
            <footer>
              <ShieldCheck />
              Только для доверенного агента. Строка подключения даёт доступ к
              редакторам.
              <span className="flex" />
              <Monitor />
              Порт {s.port}
            </footer>
          </section>
        ) : page === 8 ? (
          <><ExecutorPanel tasks={desk.tasks} talk={id=>{focusTask(id);go(7)}} settings={()=>settings("api")} open={root=>{
            if(web&&web.root!==root&&!window.confirm("Сменить выбранную папку в новой задаче? Файлы сохранятся."))return
            setWeb({root,url:"",stack:["html"],blender:false,edit:false,environment:false,commands:false,input:false,build:false})
            go(4);chooseWeb(true)
          }}/>
          <WebDesk change={(root,url)=>setWeb(old=>old?.root===root?{...old,url}:old)} tasks={desk.tasks} draft={web} create={()=>{go(4);chooseWeb(true)}} talk={id=>{focusTask(id);go(7)}}/></>
        ) : page === 7 ? (
          <Dialog criticSettings={criticSettings} key={jump.revision} initialTab={jump.tab}
            unread={desk.unread.map(x=>x.project)}
            monitor={s.monitor}
            connected={ready}
            works={()=>go(1)}
            focus={focus}
            onSelect={focusTask}
            seen={desk.seen}
            start={() => {
              setManual(false);
              go(4);
            }}
          />
        ) : page === 6 ? (
          pref==="api"?<ApiSettings api={api}/>:pref==="critic"?
          <CriticSettings control={criticDefaults} target={criticTarget==="new"?undefined:criticTarget}
            linked={()=>trackCritic(v=>v&&v!=="new"?{...v,linked:true}:v)}
            back={!criticTarget?undefined:()=>criticTarget==="new"?navigate(4):openAlert(criticTarget.id,"critic_open")}/>:<Preferences section={pref} {...{ s, theme, setTheme, perform, setConfirm }} />
        ) : page !== 4 ? (
          <LibraryPage
            talk={id=>{focusTask(id);go(7)}}
            follow={(src) => {
              link(src);
              setManual(false);
              go(4);
            }}
            key={page + String(external)}
            {...{ page, s, say, ready }}
          />
        ) : null}
        </RecoveryBoundary>
        <div hidden={page !== 4 || manual}>
          <RecoveryBoundary area="Новая задача">
          {!external&&<div className="task-mode" role="group" aria-label="Тип проекта">
            <button aria-pressed={!webMode} onClick={()=>chooseWeb(false)}><Layers3/>Редакторы</button>
            <button aria-pressed={webMode} onClick={()=>chooseWeb(true)}><Globe/>Web и Three.js</button>
            <span>{webMode?"HTML, Vite, Next.js или Three.js":"Blender, Unity или Babylon.js"}</span>
          </div>}
          <NewTask babylonMode={s.babylonMode}
            webPanel={webMode&&!external&&<WebProject active={page===4&&!manual} project={web} set={setWeb}/>}
            webTarget={webMode && web && !external?{stack:web.stack,environment:web.environment,commands:web.commands,blender:web.blender,input:web.input,edit:web.edit,build:web.build}:undefined}
            enableBlender={()=>setWeb(old=>old?{...old,blender:true}:old)}
            webRevision={webMode&&!external?web?.root+"|"+web?.url:undefined}
            criticControls={!external && <CriticHint options={criticDefaults.options} open={()=>criticSettings("new")}/>}
            vault={call}
            key={source?.id + ":" + source?.rev}
            desktop
            source={webMode&&!external?undefined:source}
            unlink={() => link(undefined)}
            connected={ready}
            canRemember={ready && (!external || !!s.version?.match(/^(?:[89]|10|11|12)\./))}
            manual={() => setManual(true)}
            archive={() =>
              call("open", { group: "agent" }).catch((e) => say(String(e)))
            }
            attachments={(value,commit)=><Attachments value={value} commit={commit} active={page===4&&!manual}/>}
            submit={async (text, id, spec) => {
              if (ready) await call("task", { text, id, spec, web:spec.webProject?web:undefined, criticDefaults: !external && spec.history && spec.save ? criticDefaults.options : undefined });
              else await call("copy", { text, connect: false });
            }}
          />
          </RecoveryBoundary>
        </div>
        {manual && page === 4 && (
          <RecoveryBoundary area="Профили"><Suspense fallback={<p>Загружаем профили…</p>}>
            <button
              style={{ marginBottom: 15 }}
              onClick={() => setManual(false)}
            >
              ← К простой задаче
            </button>
            <Builder ready={ready} say={say} />
          </Suspense></RecoveryBoundary>
        )}
      </main>
      {msg && (
        <div className="toast" role="status">
          {msg}
        </div>
      )}
      {confirm && (
        <div className="backdrop" onMouseDown={() => setConfirm("")}>
          <div className="modal small" role="alertdialog" aria-modal="true" aria-label={confirm==="restart"?"Перезапустить мост":"Остановить мост"} onKeyDown={e=>{if(e.key==="Escape") setConfirm("")}} onMouseDown={(e) => e.stopPropagation()}>
            <h2>
              {confirm === "restart"
                ? "Перезапустить мост?"
                : "Остановить мост?"}
            </h2>
            <p>
              Связь с агентом прервётся. Дождитесь окончания активных операций.
              При запуске вы получите новый ключ.
            </p>
            <div className="line">
              <button
                autoFocus
                onClick={() => setConfirm("")}
                onKeyDown={(e) => e.key === "Escape" && setConfirm("")}
              >
                Отмена
              </button>
              <button className="primary" onClick={() => perform(confirm)}>
                {confirm === "restart" ? "Перезапустить" : "Остановить"}
              </button>
            </div>
          </div>
        </div>
      )}
    </ApiContext.Provider>
  );
}
createRoot(document.getElementById("root")!).render(<RecoveryBoundary area="Bridge Studio"><App /></RecoveryBoundary>);

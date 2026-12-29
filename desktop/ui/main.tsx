import { CriticHint, CriticSettings, useCriticDefaults, type CriticTarget } from "./CriticDefaults";
import { ApiContext } from "../../src/ApiRoute";
import { ApiSettings, useAccounts } from "./ApiSettings";
import {Attachments} from "./Attachments"
import { useEffect, useState, useRef, lazy, Suspense, memo } from "react";
import { createRoot } from "react-dom/client";
import {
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
import { Alerts, AgentStatus } from "./Alerts";
import { Desk, useTasks } from "./Desk";
import Dialog from "./Dialog";
import { Updates } from "./Updates";
import { MessageCircle } from "lucide-react";

const Builder = lazy(() => import("./builder"));
const pages = [
  ["Обзор", LayoutDashboard],
  ["Мои работы", Layers3],
  ["Файлы", FolderOpen],
  ["Запросы", Activity],
  ["Новая задача", Sparkles],
  ["Скиллы", Library],
  ["Настройки", SlidersHorizontal],
  ["Диалог", MessageCircle],
] as const;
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
  const desk = useTasks();
  const [focus, focusTask] = useState("");
  const [jump, setJump] = useState({revision:0, tab:"Диалог"});
  const opened=useRef(0);
  function openAlert(id:string,kind=""){
    if(!id){ if(kind==="lost")go(0); else settings("alerts"); return }
    setJump(j=>({revision:j.revision+1,tab:kind.startsWith("critic_")?"Критик":kind==="image"?"Превью":"Диалог"}));
    focusTask(id);go(7);
  }
  const [manual, setManual] = useState(false);
  const [source, link] = useState<TaskSource>();
  const [s, set] = useState<Status>(),
    [page, go] = useState(0),
    [pref, setPref] = useState("connect"),
    [msg, notify] = useState(""),
    [busy, setBusy] = useState(false),
    [error, fail] = useState(""),
    [confirm, setConfirm] = useState(""),
    [theme, setTheme] = useState(localStorage.getItem("theme") || "dark");
  const timer = useRef<number>(0);
  function say(text: string) {
    notify(text);
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => notify(""), 4200);
  }
  async function update() {
    try {
      const info=await call<Status>("status");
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
    }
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
    localStorage.setItem("theme", theme);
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
          ? "Мост работает"
          : "Ожидание редактора";
  const hint = !s.active
    ? "Соедините агента с Blender и Unity, чтобы он мог работать в открытых редакторах."
    : !ready
      ? "Проверяем серверы и получаем адрес подключения."
      : s.tunnelPending
        ? "Адрес можно скопировать. Cloudflare пока не ответил. Если агент не подключается, дождитесь подтверждения перед отправкой."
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
        aria-label={label}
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
      <aside>
        <div className="brand">
          <div className="brandmark">
            <Link2 />
          </div>
          <span>Bridge Studio</span>
        </div>
        <small>Рабочее место</small>
        {[4, 0, 7, 1].map(nav)}
        <small>Инструменты</small>
        {[2, 3, 5].map(nav)}
        <div className="flex" />
        {nav(6)}
        <div className="version" title={"Bridge Studio 6.7.0 · MCP "+(external ? s.version : "12.15")}>
          <i className={ready ? "lit" : ""} />
          MCP Bridge {external ? s.version : "12.15"}
          <span>v6.7.0</span>
        </div>
      </aside>
      <main className={page===7?"chat-page":page===6?"preferences-page":page===4?"compose-page":""}>
        <header>
          <h1>{pages[page][0]}</h1>
          <div className="flex" />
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
        {page===6 && <nav className="pref-switch" aria-label="Раздел настроек">
          {[["connect","Подключение"],["app","Хранение и вид"],["api","API и модели"],["critic","Критик"],["alerts","Уведомления"],["updates","Обновления"]].map(([key,title])=>
            <button key={key} aria-pressed={pref===key} onClick={()=>setPref(key)}>{title}</button>)}
        </nav>}
        <Updates running={!!s.active || !!s.legacy} settings={page===6 && pref==="updates"} />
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
            back={!criticTarget?undefined:()=>criticTarget==="new"?go(4):openAlert(criticTarget.id,"critic_open")}/>:<Preferences section={pref} {...{ s, theme, setTheme, perform, setConfirm }} />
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
        <div hidden={page !== 4 || manual}>
          <NewTask babylonMode={s.babylonMode}
            criticControls={!external && <CriticHint options={criticDefaults.options} open={()=>criticSettings("new")}/>}
            vault={call}
            key={source?.id + ":" + source?.rev}
            desktop
            source={source}
            unlink={() => link(undefined)}
            connected={ready}
            canRemember={ready && (!external || !!s.version?.match(/^(?:[89]|10|11|12)\./))}
            manual={() => setManual(true)}
            archive={() =>
              call("open", { group: "agent" }).catch((e) => say(String(e)))
            }
            attachments={(value,commit)=><Attachments value={value} commit={commit} active={page===4&&!manual}/>}
            submit={async (text, id, spec) => {
              if (ready) await call("task", { text, id, spec, criticDefaults: !external && spec.history ? criticDefaults.options : undefined });
              else await call("copy", { text, connect: false });
            }}
          />
        </div>
        {manual && page === 4 && (
          <Suspense fallback={<p>Загружаем профили…</p>}>
            <button
              style={{ marginBottom: 15 }}
              onClick={() => setManual(false)}
            >
              ← К простой задаче
            </button>
            <Builder ready={ready} say={say} />
          </Suspense>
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
createRoot(document.getElementById("root")!).render(<App />);

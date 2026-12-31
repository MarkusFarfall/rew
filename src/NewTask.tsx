import {type WebTarget} from "./webMethods";
import {intent,webGuideLimit} from "./webPlan";
import {availableFor,engines,library,mergeWeb} from "./library";
import { useState, useRef, useEffect } from "react";
import {
  Copy,
  ChevronDown, Settings2, Check, Package, Undo2, PlugZap,
  Sparkles,
  ArrowUpRight,
  Eye,
  Layers3,
  X,
} from "lucide-react";
import {
  initial,
  makeId,
  route,
  specification,
  studioTask,
  readOnlyRequest,
  journalSize,
  brief,
  Settings,
  Spec,
  TaskSource,
} from "./tasks";
import "./new-task.css";
import { usePlanner } from "./Planner";
import { sensitive } from "./nyx";
import routes from "./routes.json";

const examples = [
  [
    "Самолёт и сцена",
    "Создай реалистичную модель самолёта на свой выбор и красивую сцену с ним в Blender. Сделай так, чтобы потом можно было снять с ним фильм.",
  ],
  [
    "Интерфейс и ворона",
    "В Unity поправь интерфейс, добавь эффекты, оживи ворону, сейчас она статичное изображение. Придумай логику и анимацию клика по ней.",
  ],
  [
    "Игра с нуля",
    "Сделай в Unity небольшую 2D игру про курьера с препятствиями, прогрессом и перезапуском уровня.",
  ],
  [
    "Фильм",
    "Сними в Blender фильм про этот самолёт. Покажи взлёт, полёт над горами и посадку. Сохрани исходную модель.",
  ],
];
type Props = {
  source?: TaskSource;
  unlink?: () => void;
  connected: boolean;
  canRemember: boolean;
  desktop?: boolean;
  criticControls?: React.ReactNode;
  webPanel?:React.ReactNode;
  webTarget?:WebTarget;
  webRevision?:string;
  enableBlender?:()=>void;
  babylonMode?:string;
  vault?: (action: string, fields?: object) => Promise<string>;
  en?: boolean;
  manual: () => void;
  submit: (text: string, id: string, spec: Spec) => Promise<void>;
  connection?: string;
  setConnection?: (v: string) => void;
  archive: () => void;
  attachments?: (value:string[],commit:(v:string[])=>void)=>React.ReactNode;
};
const labels: Record<string, string> = {
  blender: "Blender",
  unity: "Unity",
  both: "Blender + Unity",
  babylon:"Babylon.js", "babylon-blender":"Babylon.js + Blender",
  "babylon-unity":"Babylon.js + Unity", "babylon-blender-unity":"Все три",
  auto: "Авто",
  edit: "Доработка",
  create: "С нуля",
  audit: "Только анализ",
};
// Independent drafts keep attachments, editor options and access scope separate.
function useDraft<T>(web:boolean,init:T|(()=>T)){
  const editor=useState<T>(init)
  const site=useState<T>(init)
  return web?site:editor
}
export default function NewTask(p: Props) {
  const web=!!p.webPanel
  const missingProject=web&&!p.webTarget
  const [task, write] = useDraft(web,""),
    [o, set] = useDraft<Settings>(web,() => {
      try { return {...initial, web:localStorage.getItem("studio.webSearch") !== "off"} }
      catch { return initial }
    }),
    [show, view] = useState(false),
    [busy, wait] = useState(false),
    [msg, notify] = useState(""),
    [refs, attach] = useDraft<string[]>(web,[]);
  const [pasting,pasteBusy]=useState(false);
  async function paste(e:React.ClipboardEvent<HTMLTextAreaElement>){
    const files=Array.from(e.clipboardData.files);
    if(!files.length)return; // Keep native text insertion, selection and undo.
    if(!p.desktop||!p.vault){notify("Вставка файлов доступна в Bridge Studio.");return}
    e.preventDefault();
    if(pasting||busy)return;
    pasteBusy(true);
    try{
      for(const file of files){
        if(file.size>20*1024*1024)throw Error("Файл больше 20 МБ. Добавьте его через «Файлы».");
        const data=await new Promise<string>((resolve,reject)=>{
          const r=new FileReader();
          r.onload=()=>resolve(String(r.result));
          r.onerror=()=>reject(Error("Не удалось прочитать файл"));
          r.readAsDataURL(file);
        });
        const name=await p.vault("import_bytes",{group:"references",name:file.name||"clipboard.png",data});
        attach(old=>[...new Set([...old,name])]);
      }
    }catch(err){notify(String(err))}
    finally{pasteBusy(false)}
  }
  const [removed,restore]=useDraft(web,"")
  const preview=useRef<HTMLDialogElement>(null)
  const [review,setReview]=useState({signature:"",prefix:"",error:false})
  const [id, change] = useState(makeId);
  const textarea = useRef<HTMLTextAreaElement>(null);
  const [manual, chooseGuides] = useDraft<string[]|undefined>(web,undefined);
  const [pinned,pin]=useDraft<string[]>(web,[])
  const [excluded,exclude]=useDraft<string[]>(web,[])
  const [query, searchGuides] = useDraft(web,"");
  const [topic, filterGuides] = useDraft(web,"");
  const scope=web?(p.webTarget?.blender?"web-blender":"web"):o.engine
  const pool = availableFor(scope);
  const filter=pool.some(g=>g.engine===topic)||web&&topic==="projects"?topic:""
  const visibleGuides = pool.filter(g=>(!filter || g.engine===filter || filter==="projects"&&g.id.startsWith("project-")) &&
    (g.match.test(web?intent(query.trim()):query.trim().toLowerCase()) || (g.title+" "+g.work+" "+g.id+" "+g.pattern).toLowerCase().includes(query.trim().toLowerCase())));
  // Read-only intent must reach both planner stages before the task is compiled.
  const autoAudit=p.desktop && o.mode==="auto" && readOnlyRequest(task);
  const target=p.webTarget;
  const inputSpec = specification(
    task,
    { ...o, ...(target?{engine:target.blender?"blender" as const:"auto" as const,webProject:target}:{}), mode:autoAudit?"audit":o.mode, history: o.history && p.canRemember },
    p.source,
    refs,
    manual,
  );
  if(target&&!manual){
    inputSpec.pinned=pinned.filter(id=>pool.some(g=>g.id===id))
    inputSpec.excluded=excluded.filter(id=>pool.some(g=>g.id===id))
    inputSpec.guides=mergeWeb(scope,[...inputSpec.pinned,...inputSpec.guides],excluded).map(g=>g.id)
  }
  const ai = usePlanner(inputSpec, p.vault,undefined,p.webRevision);
  const h = ai.hints;
  const merged={...inputSpec,hints:h??inputSpec.hints,guides:ai.selected?.ids??inputSpec.guides};
  const spec=p.desktop?studioTask(merged):merged;
  const activeGuides=h?.production?.ids ?? ai.selected?.ids ?? spec.guides;
  const rows=spec.outcomes??[]
  const unavailable=rows.filter(o=>o.blocked)
  function resetGuides(){
    chooseGuides(undefined);pin([]);exclude([])
  }
  function toggleGuide(id:string,on:boolean){
    const keep=(ids:string[])=>ids.filter(k=>k!==id&&!(on&&id.startsWith("project-")&&k.startsWith("project-")))
    if(!web||manual){
      chooseGuides([...keep(manual??activeGuides),...(on?[id]:[])])
    }else{
      pin([...keep(pinned),...(on?[id]:[])])
      exclude([...excluded.filter(k=>k!==id),...(on?[]:[id])])
    }
  }
  const plan = h || p.desktop
      ? {
          engine: spec.hints.editor,
          mode: spec.hints.mode,
          candidates: routes.filter((r) =>
            r.skills.some((k) => spec.hints.skills.includes(k)),
          ),
        }
      : route(task, {...o,engine:spec.engine,mode:spec.mode}),
    audit = spec.mode === "audit";
  const signature = JSON.stringify(spec);
  useEffect(() => {
    change(makeId());
    notify("");
  }, [signature,p.connected,p.connection,p.en,p.webRevision]);
  const reviewNeeded=!!(p.desktop&&p.vault&&p.connected&&show);
  useEffect(()=>{
    if(show)preview.current?.showModal()
    else preview.current?.close()
  },[show]);
  useEffect(()=>{
    if(!reviewNeeded||!p.vault)return;
    let active=true;
    void p.vault("task_preview",{spec:JSON.parse(signature)}).then(prefix=>{
      if(active)setReview({signature,prefix,error:false});
    }).catch(()=>{if(active)setReview({signature,prefix:"",error:true})});
    return ()=>{active=false};
  },[reviewNeeded,signature]);
  function toggle(k: keyof Settings, v: unknown) {
    if (k === "web") {
      try { localStorage.setItem("studio.webSearch", v ? "on" : "off") } catch {}
    }
    if(k==="engine" && o.engine!==v){chooseGuides(undefined);filterGuides("");searchGuides("")}
    set((prev) => ({ ...prev, [k]: v }));
  }
  function buttons(
    k: keyof Settings,
    name: string,
    opts: Record<string, string>,
  ) {
    if(p.desktop)return <label className="nt-choice">
      <span>{name}</span>
      <select aria-label={name} value={k==="engine"&&o.engine.startsWith("babylon")?"babylon":String(o[k])}
        onChange={e=>toggle(k,e.target.value)}>
        {Object.entries(opts).map(([v,n])=><option key={v} value={v}>{n}</option>)}
      </select>
    </label>;
    return (
      <div className="nt-row">
        <b>{name}</b>
        <div>
          {Object.entries(opts).map(([v, n]) => (
            <button
              key={v}
              aria-pressed={o[k] === v || (v==="babylon" && o.engine.startsWith("babylon"))}
              onClick={() => toggle(k, v)}
            >
              {n}
            </button>
          ))}
        </div>
      </div>
    );
  }
  function flag(k: keyof Settings, title: string, disabled = false) {
    return (
      <label>
        <input
          type="checkbox"
          checked={!disabled && !!o[k]}
          disabled={disabled}
          onChange={(e) => toggle(k, e.target.checked)}
        />
        {title}
      </label>
    );
  }
  function promptText(masked=false){
    const connection=!p.connected?"":masked?"•••":p.desktop?"{{BRIDGE_CONNECT}}":p.connection||"";
    return brief(spec,id,connection,p.en,false,"",!!p.desktop);
  }
  async function send() {
    if (!task.trim() || ai.pending || busy || pasting) return;
    if(missingProject)return notify("Выберите папку или создайте проект Web.")
    if(target && audit)return notify("Для анализа Web отключите запись в папку и выберите режим «Доработать».")
    if(target && (!spec.history || !spec.save || !p.connected))return notify("Для Web подключите мост и включите историю и сохранение. Для проверки без правок выключите доступ к записи в карточке Web.");
    if(spec.history&&journalSize(spec)>=96000)
      return notify("Задание превышает лимит журнала. Сократите ТЗ или план в редакторе перед копированием.");
    if (ai.containsKey || sensitive(task))
      return notify("Уберите ключи из задания.");
    if (
      p.connection?.trim() &&
      !/^(?:MCP-CONNECT\s+)?https?:\/\/[^\s#]+#[\w-]{16,}$/.test(
        p.connection.trim(),
      )
    ) {
      notify("Проверьте строку MCP-CONNECT целиком, включая ключ.");
      return;
    }
    if (
      /MCP-CONNECT\s+https?:|BRIDGE_TOKEN\s*=|https?:\/\/[^\s]+#[\w-]{16,}|\{\{BRIDGE_CONNECT\}\}/i.test(
        task,
      )
    ) {
      notify(
        "Уберите ключ из описания. Используйте отдельную строку подключения.",
      );
      return;
    }
    wait(true);
    try {
      await p.submit(promptText(),id,spec);
      notify(
        p.connected ? "Скопировано. Вставьте задание в новый чат с агентом." : "Скопировано без подключения. Для работы в редакторе передайте агенту адрес моста.",
      );
    } catch (e) {
      notify(String(e));
    } finally {
      wait(false);
    }
  }
  const copyLabel = busy?"Копирую…":web&&!p.connected?"Нужен мост":p.connected?"Скопировать задание":"Копировать без моста"
  const blocked = missingProject || (web&&!p.connected) || pasting || busy || !task.trim() || ai.pending
  const success=msg.startsWith("Скопировано")
  const actions=<>
        {ai.pending?<div className="nt-plan-help">
        <span>{ai.busy?"Идёт подбор навыков…":!task.trim()?"Сначала опишите задачу.":"Для копирования запустите подбор через ИИ или выберите бесплатный режим."}</span>
        {!ai.busy&&<button onClick={ai.local}>Продолжить без ИИ</button>}</div>:
        <div className="nt-actions">
          <button disabled={blocked} onClick={send} title="Скопировать · Ctrl + Enter">{success?<Check/>:<Copy/>}{copyLabel}</button>
          <button disabled={missingProject||!task.trim()||ai.containsKey||sensitive(task)} onClick={()=>view(true)}><Eye/>Просмотр</button>
          {!p.desktop&&<button onClick={p.archive} title="Скачать архив агента"><Package/>ZIP агента</button>}
        </div>}
        <p role="status" data-state={msg?(success?"ok":"error"):""}>{msg||(web?(!p.connected?"Запустите мост вверху окна, чтобы передать проект агенту.":"Передайте задание в приватный чат. Проверьте доступ к папке."):!p.connected?"Без моста у агента нет доступа к редакторам.": "Вставьте промт в приватный чат. Подключение даёт доступ к редакторам.")}</p>
  </>;
  return (
    <div className="newtask">
      <div className="nt-top">
        <div>
         {(!p.desktop||p.source)&&<h2>{p.source?"Что изменить в результате?":"Что нужно сделать?"}</h2>}
         <p>{p.desktop?"Опишите результат, ограничения и то, что важно сохранить.":"Опишите задачу своими словами. Агент получит один готовый промт."}</p>
        </div>
        {!p.desktop && <button onClick={p.manual}>
          <Layers3 />
          Выбрать профиль
          <ArrowUpRight />
        </button>}
      </div>
      <div className="nt-layout">
      <div className="nt-write">
      {p.source && (
        <div className="nt-origin">
          <span>
            Исходник · {p.source.title} · версия {p.source.rev}
          </span>
          <button onClick={p.unlink} title="Отвязать исходник">
            <X />
          </button>
        </div>
      )}
      {p.webPanel}
      <div className="nt-entry">
        <textarea
          ref={textarea}
          onPaste={paste}
          aria-label="Задача"
          maxLength={7000}
          value={task}
          onChange={(e) => {write(e.target.value);restore("")}}
          onKeyDown={e=>{if((e.ctrlKey||e.metaKey)&&e.key==="Enter"&&!e.nativeEvent.isComposing){e.preventDefault();void send()}}}
          placeholder={
            web?"Например, сделай адаптивный каталог с поиском и корзиной…":p.source
              ? examples[3][1]
              : "Например, создай самолёт и поставь его на аэродром на закате…"
          }
        />
        <div className="nt-tools">
          {!task && removed&&<button onClick={()=>{write(removed);restore("");textarea.current?.focus()}}><Undo2/>Вернуть текст</button>}
          {p.desktop&&!web&&!removed&&!task&&<select aria-label="Примеры задач" value="" onChange={e=>{write(e.target.value);textarea.current?.focus()}}>
            <option value="" disabled>Примеры задач</option>{examples.slice(p.source?3:0,p.source?4:3).map(([n,t])=><option key={n} value={t}>{n}</option>)}
          </select>}
          {!p.desktop&&!removed&&!task&&examples.slice(p.source ? 3 : 0, p.source ? 4 : 3).map(([n, t]) => (
            <button
              key={n}
              onClick={() => {
                write(t);
                textarea.current?.focus();
              }}
            >
              {n}
            </button>
          ))}
          {task && <span className="nt-count">{task.length.toLocaleString("ru")} / 7 000</span>}
          {task && (
            <button
              className="nt-clear"
              title="Очистить задачу"
              onClick={() => {restore(task);write("");resetGuides();textarea.current?.focus()}}
            >
              <X />
            </button>
          )}
        </div>
      </div>
      {web&&target&&rows.length>0&&<div className="nt-requirements">
        <details>
          <summary>В задании · {rows.length-unavailable.length} из {rows.length} требований</summary>
          <ul>{rows.map(o=><li key={o.id} className={o.blocked?"missing":""}>{o.title}
            {o.blocked&&<small> · {o.blocked}</small>}
            {o.id==="sound"&&o.title==="Реальные звуки"&&<small> · Проверить источник записей</small>}
          </li>)}</ul>
          <p>Список составлен по тексту. Агент проверит результат во время работы.</p>
        </details>
        {!!unavailable.length&&<div role="status">Для создания модели нужен Blender.
          {p.enableBlender&&<button type="button" onClick={p.enableBlender}>Подключить Blender к задаче</button>}
        </div>}
      </div>}
      {pasting&&<p role="status">Добавляю вложения…</p>}
      {p.attachments?.(refs, attach)}
      {!p.desktop && <div className="nt-link">
        <label htmlFor="nt-connect"><PlugZap/>Подключение <span>{p.connected?"Добавлено":"Необязательно"}</span></label>
        <div>
          <input id="nt-connect" className="nt-connect" type="password" autoComplete="off" placeholder="Вставьте строку MCP-CONNECT из Studio" value={p.connection} onChange={(e)=>p.setConnection?.(e.target.value)}/>
          {p.connection&&<button onClick={()=>p.setConnection?.("")}>Забыть</button>}
        </div>
      </div>}
      <div className="nt-planner">{ai.panel(p.desktop && <button type="button"
        className="nyx-run" disabled={blocked} onClick={send} title="Ctrl + Enter">
        {success?<Check/>:<Copy/>}{success?"Скопировано":copyLabel}
      </button>)}
      {p.desktop && h && msg && !success && <p role="alert">{msg}</p>}</div>
      {task.trim() && !ai.pending && (
        <details className="nt-route">
          <summary><Sparkles/>
            <strong>{h ? "Подбор Nyxos" : "Навыки по задаче"}</strong>
            <span>
              {target?"Web":labels[plan.engine]} · {labels[plan.mode]}
            </span><ChevronDown/>
          </summary>
          <div>
            {plan.candidates.map((c) => (
              <span key={c.title} title={c.skills.join(", ")}>
                {c.title}
              </span>
            ))}
          </div>
          <p>{target?"Агент сверит план с проектом в браузере.":"Агент уточнит выбор по открытой сцене."}</p>
          <ul>{[...new Set(spec.hints.skills)].map(v=><li key={v}>{v}</li>)}</ul>
        </details>
      )}
      </div>
      <div className="nt-card nt-options">
        {p.desktop&&<div className="nt-commit">{actions}</div>}
        <h3><Settings2/>Параметры</h3>
        {missingProject?<p>Откройте папку или выберите шаблон сайта.</p>:target?<p>{target.blender?"Web + Blender":"Web"} · {target.edit?"Можно вносить правки":"Только чтение"}</p>:buttons("engine", "Редакторы", {
          auto: "Авто",
          blender: "Blender",
          unity: "Unity",
          both: p.desktop?"Blender + Unity":"Оба",
          babylon:"Babylon.js",
        })}
        {spec.engine.startsWith("babylon") && <div className="hub-card">
          <b>Основная сцена · Babylon.js</b>
          <div className="nt-flags">{["blender","unity"].map(k=><label key={k}>
            <input type="checkbox" checked={spec.engine.includes(k)} onChange={()=>{
              const others=["blender","unity"].filter(v=>v===k?!spec.engine.includes(v):spec.engine.includes(v));
              toggle("engine",["babylon",...others].join("-"))
            }}/>{k==="blender"?"Модели из Blender":"Также Unity"}</label>)}</div>
          <p>{!p.desktop?"Для подключения используйте Bridge Studio 6.1 или новее.":p.babylonMode==="edit"?"Редактирование разрешено настройками моста.":p.babylonMode==="read"?"Мост разрешает только просмотр.":"Включите Babylon.js в настройках подключения и перезапустите мост."}</p>
          {!p.desktop&&<button type="button" onClick={p.archive}>{p.desktop?"Открыть папку агента":"Скачать ZIP агента"}</button>}
          <p>Если агент не может скачать архив, приложите mcp-agent-v12.7.zip к сообщению.</p>
        </div>}
        {buttons("quality", "Проработка", {
          quick: "Быстро",
          standard: "Стандарт",
          maximum: "Максимум",
        })}
        {p.desktop&&<p className="nt-quality-note">{{
          quick:"Основной результат и проверка самого опасного сбоя.",
          standard:"Проверка каждого требования и связанных функций.",
          maximum:"Детальная сверка и повторные проверки без лишних рендеров."
        }[o.quality]}</p>}
        {!p.desktop && <>
        <div className="nt-flags">
          {flag("save", "Сохранить результат", audit)}
          {flag("history", "История и диалог", audit || !p.canRemember)}
        </div>
        <p>
          {audit
            ? "Только осмотр. Правки и запись отключены."
            : !p.canRemember
              ? "Для истории нужен подключённый мост версии 8 или новее."
              : spec.history
                ? p.desktop
                  ? "Задача появится в «Моих работах». Вы сможете писать агенту и продолжить с сохранённого этапа."
                  : "Агент сохранит прогресс в истории моста."
                : "Разовая задача без сохранения истории."}
        </p>
        </>}
        {p.desktop && <p className="nt-overview">{audit?"Только анализ · без правок и записи":
          [task.trim()&&(target?"Web":labels[spec.hints.editor]),task.trim()&&labels[spec.mode],spec.history?"История и диалог":"Без истории",spec.save?"С сохранением":"Только в памяти",!spec.web&&"Без поиска",spec.paid&&"Платные сервисы"].filter(Boolean).join(" · ")}</p>}
        {p.desktop && !audit && spec.history && spec.save && p.criticControls}
        {p.desktop && !audit && p.canRemember && (!spec.history || !spec.save) &&
          <p className="nt-quality-note">{!spec.history?"Без истории не будет диалога и автоматической критики.":"Без сохранения агент работает в памяти. Снимки, экспорт и автокритика отключены."}</p>}
        <details>
          <summary>
            {(p.desktop && (!o.history||!o.save)) || o.mode!==initial.mode || o.freedom!==initial.freedom || o.paid!==initial.paid || o.web!==initial.web || o.backup!==initial.backup ? "Настройки изменены" : "Ещё настройки"} <ChevronDown />
          </summary>
          {buttons("mode", "Режим", {
            auto: "Авто",
            create: "С нуля",
            edit: "Доработать",
            audit: "Анализ",
          })}
          {(!p.desktop||!audit)&&buttons("freedom", "Самостоятельность", {
            strict: "По заданию",
            balanced: "Баланс",
            creative: "Творчески",
          })}
          <div className="nt-flags">
            {p.desktop&&!web&&!audit&&flag("save","Сохранить результат")}
            {p.desktop&&!web&&!audit&&flag("history","История и диалог",!p.canRemember)}
            {(!p.desktop||spec.save)&&flag("backup", "Резервная копия", !spec.save)}
            {flag("web", "Поиск референсов в сети")}
            {(!p.desktop||!audit)&&flag("paid",p.desktop?"Платные сервисы для агента":"Разрешить платные сервисы",audit)}
          </div>
          {p.desktop&&<><p>{!p.canRemember?"Для истории и критика нужен мост. ":""}Лимит критика и оплата планировщика настраиваются отдельно.</p>
            <div className="nt-more">
              <button type="button" onClick={p.manual}>Выбрать профиль <ArrowUpRight/></button>
              <button type="button" onClick={p.archive} title="Показать архив в Проводнике"><Package/>ZIP агента</button>
            </div></>}
        </details>
      </div>
      <div className="nt-end">
        {!p.desktop&&actions}
      <details className="guide-shelf">
        <summary>Библиотека промтов <small>{manual?manual.length?"Только выбранные":"Без шаблонов":web&&pinned.length?"С закреплёнными":ai.selected?"Подбор ИИ":"Авто"} · {activeGuides.length} из {pool.length}</small>{p.desktop&&<ChevronDown/>}</summary>
        {web?<p>Вставка примера меняет только текст. Закрепите нужные шаблоны, остальные Studio подберёт по задаче. Снятая отметка исключает шаблон до сброса.</p>:<p>ИИ выбирает и объединяет до пяти шаблонов. В бесплатном режиме используются исходные тексты. Выбор вручную заменяет автоподбор. В режиме «Авто» выбранные шаблоны задают редакторы. При смене редактора вернётся автоматический режим.</p>}
        <div className="guide-tools">
          <button type="button" aria-pressed={!manual} onClick={resetGuides}>Авто</button>
          {web&&<button type="button" aria-pressed={!!manual?.length} disabled={!activeGuides.length} onClick={()=>chooseGuides(activeGuides)}>Только выбранные</button>}
          {web&&(excluded.length>0||pinned.length>0)&&<button type="button" onClick={resetGuides}>Сбросить выбор</button>}
          <button type="button" onClick={()=>chooseGuides([])}>Без шаблонов</button>
          <select aria-label="Редактор шаблона" value={filter} onChange={e=>filterGuides(e.target.value)}>
            <option value="">Все доступные</option>{web&&<option value="projects">Готовые проекты</option>}
            {Object.entries(engines).filter(([id])=>pool.some(g=>g.engine===id)).map(([id,t])=><option key={id} value={id}>{t}</option>)}
          </select>
          <input type="search" value={query} aria-label="Поиск промтов" placeholder={web?"Например, каталог или R3F":"Например, локти"} onChange={e=>searchGuides(e.target.value)}/>
        </div>
        <div className="guide-tools">{library.filter(g=>activeGuides.includes(g.id)).map(g=><button type="button" key={g.id} onClick={()=>toggleGuide(g.id,false)}>{g.title} ×</button>)}</div>
        <div className="guide-list">
          {!visibleGuides.length && <p>Ничего не найдено. Измените запрос или редактор.</p>}
          {visibleGuides.map(g=>{
            const on=activeGuides.includes(g.id);
            return <div key={g.id}>
              <input type="checkbox" aria-label={g.title} checked={on} disabled={!on&&activeGuides.length>=(web?webGuideLimit:5)}
                onChange={()=>toggleGuide(g.id,!on)}/>
              <details><summary>{g.title} <small>{g.id.startsWith("project-")?"Проект":engines[g.engine]}</small></summary>
              {web&&on&&!manual&&<button type="button" onClick={()=>pinned.includes(g.id)?pin(pinned.filter(id=>id!==g.id)):toggleGuide(g.id,true)}>{pinned.includes(g.id)?"Открепить":"Закрепить"}</button>}
              {g.example && <p><i>{g.example}</i></p>}
              {g.reference&&g.example&&<>
                <button type="button" disabled={task.includes(g.example)||task.trimEnd().length+g.example.length+(task.trim()?1:0)>7000} onClick={()=>{
                  write(task.trim()?task.trimEnd()+"\n"+g.example:g.example!)
                  textarea.current?.focus()
                }}>{task.trim()?"Добавить к задаче":"Вставить пример"}</button>
                <p>{g.reference}</p><code className="guide-link">{g.source}</code>
              </>}{!audit && <p>{g.work}</p>}<p><b>Проверка</b> · {g.check}</p></details>
            </div>
          })}
        </div>
      </details>
      </div>
      </div>
      {show&&<dialog ref={preview} className="nt-preview" aria-label="Готовое задание" onClose={()=>view(false)} onClick={e=>{if(e.target===preview.current)view(false)}}>
        <div><div className="nt-preview-title"><strong>Готовое задание</strong><button title="Закрыть" onClick={()=>view(false)}><X/></button></div>
        <p>{p.connected?"Строка подключения скрыта в просмотре.":"Задание без подключения к редакторам."}</p>
        <pre>{reviewNeeded&&review.signature!==signature?"Сверяю задание…":
          (reviewNeeded?(review.error?"Не удалось показать локальную сверку.\n\n":review.prefix):"")+promptText(true)}</pre>
        <div className="nt-actions"><button disabled={blocked} onClick={send}><Copy/>{copyLabel}</button><button onClick={()=>view(false)}>К редактированию</button></div>
        {msg&&<p role="status">{msg}</p>}</div>
      </dialog>}
    </div>
  )
}

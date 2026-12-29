import "./critic-defaults.css";
import { useState } from "react";
import { ArrowLeft, ArrowUpRight, ScanEye, Check } from "lucide-react";
import { ApiRoute, type ApiState } from "../../src/ApiRoute";
import { ModelSwitch } from "../../src/ModelSwitch";
import { models, type Model } from "../../src/nyx";
import { call } from "./api";

const key = "studio.critic.defaults.v1";
const roles=["Авто","Арт-директор","Реализм","Анимация","Техническая проверка","Геймдизайн","Приёмка"];
const levels=["Мягкий","Обычный","Строгий"];
const modes={auto:"Авто",manual:"Вручную",off:"Выкл"};
const cadences={balanced:"Этапы и финал",economy:"Только финал",strict:"Все изменения"};
type Choice = {
  model?:Model; mode:keyof typeof modes; cadence:keyof typeof cadences;
  role:string; level:string; budget:number; discover:boolean; references:boolean;
  compare:boolean; auto_send:boolean; retry_paid:boolean;
};
const initial:Choice={mode:"auto",cadence:"balanced",role:"Авто",level:"Обычный",budget:100000,
  discover:true,references:true,compare:true,auto_send:true,retry_paid:false};
export type CriticTarget={focus?:{note:string;profile:string};id:string; title:string; linked:boolean; mode:string; budget:number; model:Model};
function read():Choice {
  try {
    const p=JSON.parse(localStorage.getItem(key)||"{}");
    const has=(map:object,k:string)=>Object.prototype.hasOwnProperty.call(map,k);
    return {...initial,
      mode:has(modes,p.mode)?p.mode:p.enabled===false?"off":"auto",
      model:has(models,p.model)?p.model:undefined,
      role:roles.includes(p.role)?p.role:initial.role,
      level:levels.includes(p.level)?p.level:initial.level,
      cadence:has(cadences,p.cadence)?p.cadence:initial.cadence,
      budget:Number.isInteger(p.budget)&&p.budget>=1000&&p.budget<=10000000?p.budget:initial.budget,
      discover:p.discover!==false,references:p.references!==false,compare:p.compare!==false,
      auto_send:p.auto_send!==false,retry_paid:p.retry_paid===true};
  } catch {return {...initial,mode:"off"}}
}
function resolved(choice:Choice,api?:ApiState) {
  const model:Model=choice.model??(api?.routes["claude-haiku-5-5"]?.length?"claude-haiku-5-5":
    api?.routes["glm-5.3-flash"]?.length?"glm-5.3-flash":"claude-haiku-5-5");
  return {...choice,model,enabled:choice.mode!=="off"&&!!api?.routes[model]?.length};
}
const price=(n:number)=>n%10000 ? String(n/1e6):(n/1e6).toFixed(2);
export function useCriticDefaults(api?: ApiState) {
  const [choice,set]=useState(read);
  const [busy,wait]=useState(false);
  async function save(next:Choice,include?:string){
    if(busy)return;
    wait(true);
    try {
      const options=resolved(next,api);
      if(next.mode!=="off"&&!options.enabled)throw Error("Сначала подключите ключ к выбранной модели.");
      const prev=localStorage.getItem(key);
      localStorage.setItem(key,JSON.stringify({...next,enabled:next.mode!=="off"}));
      try {
        await call("critic",{op:"applyDefaults",options,include});
      } catch(e){
        if(prev===null)localStorage.removeItem(key);
        else localStorage.setItem(key,prev);
        throw e;
      }
      set(next);
    } finally {wait(false)}
  }
  return {choice,options:resolved(choice,api),save,busy,api};
}
type Control=ReturnType<typeof useCriticDefaults>;
export function CriticHint({options,open}:{options:Control["options"];open:()=>void}){
  return <button type="button" className="rd-hint" onClick={open} title="Открыть настройки критика">
    <ScanEye size={16}/><span>Критик · {options.mode==="off"?"выключен":!options.enabled?"нужен ключ":
    (options.mode==="auto"?"авто":"вручную")+" · до $"+price(options.budget)+" в Nyxos"}</span><ArrowUpRight size={14}/></button>;
}
function FocusEditor({target}:{target:CriticTarget}){
  const [saved,remember]=useState(target.focus!.note);
  const [draft,set]=useState(saved);
  const [busy,wait]=useState(false),[error,fail]=useState("");
  const profile=target.focus!.profile;
  async function write(note:string){
    wait(true);fail("");
    try {
      await call("critic",{id:target.id,profile,focusNote:note});
      remember(note);set(note);
    }catch(e){fail(String(e))}finally{wait(false)}
  }
  return <details className="rd-focus">
    <summary>Критерии профиля «{profile}»</summary>
    <small>Действуют для всех работ этого профиля в рабочей папке. Текст получат критик и следующий агент. Не добавляйте секреты и ссылки.</small>
    <textarea aria-label="Особые критерии" disabled={busy} maxLength={600} placeholder="Например, сверить глубину посадки деталей с оригиналом" value={draft} onChange={e=>set(e.target.value)}/>
    <button disabled={busy||draft.trim()===saved} onClick={()=>write(draft.trim())}>Сохранить критерии</button>
    {saved&&<button disabled={busy} onClick={()=>write("")}>Очистить</button>}
    {error&&<p role="alert">{error}</p>}
  </details>
}
export function CriticSettings({control,target,back,linked}:{control:Control;target?:CriticTarget;back?:()=>void;linked:()=>void}){
  const {choice,save,busy,api}=control;
  const [form,set]=useState(choice);
  const [amount,amountSet]=useState(price(choice.budget));
  const [error,fail]=useState(""),[ok,done]=useState(false);
  const patch=(v:Partial<Choice>)=>{set(old=>({...old,...v}));fail("");done(false)};
  const options=resolved(form,api);
  const off=form.mode==="off";
  const link=target&&!target.linked;
  const limit=Math.round(Number(amount.replace(",","."))*1e6);
  const valid=Number.isInteger(limit)&&limit>=1000&&limit<=10000000;
  const active=!off&&options.enabled;
  const flags=[
    ["auto_send","Передавать замечания агенту","Агент увидит их при следующем обращении к мосту."],
    ["discover","Подбирать кадры из папки renders","Только из текущей задачи. Если агент пропустит этап, можно проверить до четырёх свежих кадров."],
    ["references","Принимать референсы агента","До шести фото за этап. Ваши образцы в приоритете."],
    ["compare","Сравнивать версии","Добавлять предыдущий проверенный кадр того же ракурса."],
    ["retry_paid","Разрешить платный повтор","При сбое шлюза или таймауте возможен один повтор через резервную модель. Нужны оба ключа и резерв API. Обе попытки могут быть платными."]
  ] as const;
  return <section className="review-defaults" aria-label="Настройки критика">
    {back&&<button className="rd-back" onClick={back}><ArrowLeft size={16}/>{target?"К задаче":"К созданию задачи"}</button>}
    <div className="rd-top"><h2><ScanEye/> Критик</h2>
      <div className="rd-modes" role="group" aria-label="Режим критика">
      {(Object.keys(modes) as Choice["mode"][]).map(mode=><button disabled={busy} key={mode} aria-pressed={mode===form.mode} onClick={()=>patch({mode})}>{modes[mode]}</button>)}
      </div></div>
    <p>{off?"Визуальная проверка отключена. Локальные замеры в редакторах продолжат работать бесплатно.":form.mode==="manual"?"Проверка в Nyxos только по вашей кнопке.":"Studio сама проверяет работу и передаёт результаты в диалог."}</p>
    <fieldset disabled={busy}>
    {!off&&<div className="rd-options">
      <div className="rd-row"><b>Модель</b><ModelSwitch label="Модель критика" value={options.model} onChange={model=>patch({model})}/></div>
      <ApiRoute model={options.model}/>
      <label className="rd-row"><b>Лимит на задачу, $</b>
      <input inputMode="decimal" value={amount} aria-invalid={!valid} onChange={e=>{amountSet(e.target.value);done(false);fail("")}}/></label>
      {!valid&&<small role="alert">Введите сумму от 0,001 до 10 долларов.</small>}
      {form.mode==="auto"&&<label className="rd-row"><b>Когда проверять</b>
        <select value={form.cadence} onChange={e=>patch({cadence:e.target.value as Choice["cadence"]})}>
        {Object.entries(cadences).map(([k,n])=><option key={k} value={k}>{n}</option>)}</select></label>}
      <small>Nyxos получает задание, недавние сообщения, кадры, референсы и доступные замеры. Расход зависит от объёма. Лимит включает резерв на незавершённые запросы.</small>
      <details><summary>Дополнительные параметры</summary>
      <label className="rd-row">Что оценивать<select value={form.role} onChange={e=>patch({role:e.target.value})}>{roles.map(v=><option key={v}>{v}</option>)}</select></label>
      <label className="rd-row">Строгость<select value={form.level} onChange={e=>patch({level:e.target.value})}>{levels.map(v=><option key={v}>{v}</option>)}</select></label>
      {flags.map(([k,n,help])=><label key={k} className="rd-check"><input type="checkbox" aria-label={n} checked={form[k]} onChange={e=>patch({[k]:e.target.checked})}/>
      <span>{n}<small>{k==="discover"&&(form.mode!=="auto"||form.cadence==="economy")?"Кадры попадут в список без фоновой проверки.":help}</small></span></label>)}
      </details>
    </div>}
    {target&&<div className="rd-task"><strong>{target.title}</strong><small>{link?
      "У задачи свои настройки. Сейчас "+(target.mode==="off"?"критик выключен":models[target.model].title+" · до $"+price(target.budget))+". При сохранении задача перейдёт на общие настройки.":
      "Использует общие настройки Studio."}</small></div>}
    <div className="rd-actions">
      <small>{off?"Отключит визуальную проверку во всех задачах этой рабочей папки.":"Для новых и подключённых задач. Уже потраченные суммы сохраняются."} Отправленный запрос нельзя отменить.</small>
      <button className="primary" disabled={(!off&&(!valid||!active))||busy} onClick={async()=>{
        try {await save({...form,budget:valid?limit:choice.budget},link?target.id:undefined);linked();done(true);fail("")}
        catch(e){fail(String(e))}
      }}>{busy?"Сохраняю…":ok?<><Check size={16}/> Сохранено</>:link?"Сохранить и подключить задачу":"Сохранить"}</button>
    </div>
    {error&&<p role="alert">{error}</p>}
    </fieldset>
    {target?.focus&&<FocusEditor target={target}/>}
  </section>
}

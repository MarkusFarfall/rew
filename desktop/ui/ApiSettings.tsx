import { useEffect, useState } from "react";
import { Check, KeyRound, ShieldCheck, Trash2, ArrowRight, RefreshCw, Clock3, CircleCheck, Plus } from "lucide-react";
import { cost, models, type Model } from "../../src/nyx";
import { groupTitle, type Group, type ApiState } from "../../src/ApiRoute";
import { call } from "./api";
import "./api-settings.css";

export function useAccounts(active:boolean){
  const [state,set]=useState<ApiState>();
  const [busy,lock]=useState(""),[error,fail]=useState("");
  const [notes,note]=useState<Partial<Record<string,string>>>({});
  async function refresh(){
    try{const s=await call<ApiState>("nyx_api");if(s?.routes)set(s)}
    catch(e){fail(String(e))}
  }
  useEffect(()=>{void refresh();if(active){
    const t=setInterval(refresh,6000);return ()=>clearInterval(t)
  }},[active]);
  async function act(op:string, fields:Record<string,unknown>={}){
    if(busy)return false;
    const slot=fields.slot as Group;
    lock(slot||op);fail("");
    if(slot)note(old=>({...old,[slot]:""}));
    try {
      let res=await call("nyx_api",{op,...fields});
      if(res.ticket){
        const ticket=res.ticket, end=Date.now()+60000;
        do{
          await new Promise(r=>setTimeout(r,350));
          res=await call("nyx_api",{op:"poll",ticket});
          if(Date.now()>end)throw Error("Проверка заняла слишком долго. Обновите страницу настроек.");
        }while(res.busy);
        if(res.error)throw res.error;
        if(op==="diagnose"){
          note(old=>({...old,diagnose:res.data.report}));
          return true;
        }
        const {group}=res.data;
        note(old=>({...old,[group]:"Группа подтверждена"}));
      }
      await refresh();
      return true;
    }catch(e){fail(String(e));return false}finally{lock("")}
  }
  return {state,busy,error,notes,act};
}
type Accounts=ReturnType<typeof useAccounts>;

type SlotName=Exclude<Group,"legacy">;
const groups:SlotName[]=["v2","v3"];
const modelId: Record<SlotName,Model>={v2:"claude-haiku-5-5",v3:"glm-5.3-flash"};
const price=(n:number)=>"$"+n.toFixed(6).replace(/0+$/,"").replace(/\.$/,"");

function KeyForm({api,slot,cancel}:{api:Accounts;slot:SlotName|"auto";cancel?:()=>void}){
  const [entry,type]=useState(""), [persist,save]=useState(true);
  const auto=slot==="auto";
  const label=auto?"Ключ Nyxos":"Ключ "+groupTitle(slot);
  return <form className="api-form" onSubmit={async e=>{
    e.preventDefault();
    if(await api.act("verify",{slot,key:entry.trim(),save:persist})){
      type("");cancel?.()
    }
  }}>
    <div className="api-input">
      <KeyRound size={16}/>
      <input type="password" autoComplete="off" aria-label={label} maxLength={512}
        value={entry} placeholder={auto?"Вставьте ключ Nyxos":"Новый ключ"} disabled={!!api.busy}
        onChange={e=>type(e.target.value)}/>
    </div>
    <label><input type="checkbox" checked={persist} onChange={e=>save(e.target.checked)}/>Запомнить в Windows</label>
    {!auto&&!persist&&api.state?.slots[slot]==="saved"&&<small>После выхода снова будет действовать сохранённый ключ.</small>}
    <div className="api-buttons">
      <button className="primary" disabled={!!api.busy||entry.trim().length<12}>
        {api.busy===slot?"Проверяю…":auto?"Подключить":"Проверить и заменить"}<ArrowRight size={15}/>
      </button>
      {cancel&&<button type="button" disabled={!!api.busy} onClick={cancel}>Отмена</button>}
    </div>
  </form>
}

function Slot({group,api}:{group:SlotName;api:Accounts}){
  const [edit,show]=useState(false), [confirm,ask]=useState(false);
  const {state,busy,notes,act}=api;
  const status=state!.slots[group], present=status!=="empty", model=modelId[group], m=models[model];
  return <section className="api-card api-model" data-slot={group}>
    <div className="api-top">
      <span className="api-group">{groupTitle(group)}</span>
      <small data-ready={present}>{present&&<CircleCheck size={14}/>}{status==="saved"?"В Windows":status==="session"?"До выхода":"Нет ключа"}</small>
    </div>
    <h3>{m.title}</h3>
    <div className="api-rate">
      <span>За пример запроса</span><b>≈ {price(cost(model,2000,500))}</b>
    </div>
    <small>За 1 млн токенов · ввод ${m.input} · вывод ${m.output}</small>
    {edit?<KeyForm api={api} slot={group} cancel={()=>show(false)}/> :
     !present?<button className="api-add" onClick={()=>document.querySelector<HTMLInputElement>(".api-new input[type=password]")?.focus()}><Plus size={15}/>Добавить ключ</button> :
     confirm?<div className="api-buttons">Удалить ключ?
        <button disabled={!!busy} onClick={async()=>{if(await act("delete",{slot:group}))ask(false)}}>Удалить</button>
        <button onClick={()=>ask(false)}>Отмена</button>
     </div>:<div className="api-buttons">
        <button disabled={!!busy} onClick={()=>act("verify",{slot:group})}>
          {notes[group]?<Check size={14}/>:<RefreshCw size={14}/>}{busy===group?"Проверяю…":notes[group]?"Проверено":"Проверить"}</button>
        <button disabled={!!busy} onClick={()=>show(true)}>Заменить</button>
        {status==="session"&&<button disabled={!!busy} onClick={()=>act("verify",{slot:group,persist:true})}>Запомнить</button>}
        <button aria-label={"Удалить ключ "+groupTitle(group)} title="Удалить ключ" disabled={!!busy} onClick={()=>ask(true)}><Trash2 size={15}/></button>
      </div>}
  </section>
}

const outcomes:Record<string,string>={
  ok:"Ответ получен",error:"Ошибка",preflight:"Проверка недоступна",mismatch:"Группа изменилась",reserve:"Отказ маршрута"
};
export function ApiSettings({api}:{api:Accounts}){
  const {state:s,busy,error,act}=api;
  const [forget,confirm]=useState(false);
  if(!s)return <p role="status">{error||"Читаю настройки…"}</p>;
  const count=groups.filter(g=>s.slots[g]!=="empty").length;
  return <div className="api-page">
    <div className="api-heading"><div><h2>Модели Nyxos</h2>
      <p>Каждая модель работает только со своей группой. Пример расчёта для 2 000 входных и 500 выходных токенов.</p></div>
      <span className="api-connected">{count} из 2 подключено</span>
    </div>
    {s.slots.legacy!=="empty"&&<section className="api-card api-old">
      <strong>Сохранён ключ из прошлой версии</strong>
      <p>Подтвердите его группу перед первым запросом. Новый ключ вводить не нужно.</p>
      <div className="api-buttons"><button className="primary" disabled={!!busy} onClick={()=>act("verify",{slot:"legacy"})}>Определить группу и перенести</button>
        <button disabled={!!busy} onClick={()=>forget?act("delete",{slot:"legacy"}):confirm(true)}>{forget?"Подтвердить удаление":"Удалить"}</button>
        {forget&&<button onClick={()=>confirm(false)}>Отмена</button>}</div>
    </section>}
    {error&&<p role="alert" className="warn">{error}</p>}
    <div className="api-buttons">
      <button disabled={!!busy} onClick={()=>act("diagnose")}><RefreshCw size={14}/>{busy==="diagnose"?"Проверяю сеть…":"Проверить сеть без ключа"}</button>
      <small role="status">{api.notes.diagnose||"Без генерации и списаний"}</small>
    </div>
    {count<2&&<section className="api-card api-new">
      <strong>{count?"Подключить вторую группу":"Подключение API"}</strong>
      <p>Studio определит группу без платной генерации. Достаточно одного ключа.</p>
      <KeyForm slot="auto" api={api}/>
    </section>}
    <div className="api-pair">{groups.map(group=><Slot key={group} api={api} group={group}/>)}</div>
    <section className="api-card api-reserve">
      <div className="api-top"><strong><ShieldCheck size={18}/>Умный резерв</strong>
        <label className="api-toggle">
          <input aria-label="Умный резерв" type="checkbox" checked={s.backup && count===2}
            disabled={!!busy||count!==2} onChange={e=>act("configure",{backup:e.target.checked})}/>
          <span/>
        </label>
      </div>
      <p>{count<2?"Для резерва нужны оба ключа. ":""}Если маршрут отклонён, Studio может один раз отправить запрос второй модели. После таймаута или ошибки оплаты повторов нет.</p>
      <details><summary>Когда сработает резерв</summary><p>Только при отсутствии модели (404) или явном отказе маршрута (403). Вместо Haiku в V2 запрос получит Flash в V3 или наоборот. Текст и вложения получит вторая модель. Расход зависит от её ответа.</p></details>
    </section>
    <section className="api-card api-log">
      <div className="api-top"><strong><Clock3 size={17}/>Недавние запросы</strong><small>За этот сеанс</small></div>
      {s.events.length===0&&<p>Здесь появятся модель, группа и расчётная стоимость последних 12 запросов.</p>}
      {s.events.map((x,i)=><div key={i} className="api-event">
        <small>{new Date(x.at*1000).toLocaleTimeString("ru")}</small>
        <b>{models[x.model].title}</b><small>{groupTitle(x.group)}</small>
        <span>{x.retry?"Резерв · ":""}{outcomes[x.state]||"HTTP "+x.state}</span>
        <strong>{x.cost==null?"—":"≈ "+price(x.cost/1e6)}</strong>
      </div>)}
    </section>
  </div>
}

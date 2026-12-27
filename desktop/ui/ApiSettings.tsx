import { useEffect, useState } from "react";
import { Check, KeyRound, Network, ShieldCheck, Trash2 } from "lucide-react";
import { models, type Model } from "../../src/nyx";
import { groupTitle, type Group, type ApiState } from "../../src/ApiRoute";
import { call } from "./api";
import "./api-settings.css";

export function useAccounts(active:boolean){
  const [state,set]=useState<ApiState>();
  const [busy,lock]=useState(""),[error,fail]=useState("");
  const [notes,note]=useState<Partial<Record<Group,string>>>({});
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
        const ticket=res.ticket, end=Date.now()+25000;
        do{
          await new Promise(r=>setTimeout(r,350));
          res=await call("nyx_api",{op:"poll",ticket});
          if(Date.now()>end)throw Error("Проверка заняла слишком долго. Обновите страницу настроек.");
        }while(res.busy);
        if(res.error)throw res.error;
        const {group,count}=res.data;
        note(old=>({...old,[group]:"Проверено · моделей в каталоге "+count}));
      }
      await refresh();
      return true;
    }catch(e){fail(String(e));return false}finally{lock("")}
  }
  return {state,busy,error,notes,act};
}
type Accounts=ReturnType<typeof useAccounts>;

function Slot({group,api}:{group:Group;api:Accounts}){
  const [entry,type]=useState(""), [edit,show]=useState(false),[persist,save]=useState(true),[confirm,ask]=useState(false);
  const {state,busy,notes,act}=api;
  const status=state!.slots[group], present=status!=="empty";
  async function run(op:string,fields={}){
    if(await act(op,{slot:group,...fields})){
      type("");show(false);ask(false)
    }
  }
  return <section className="api-card">
    <header><KeyRound size={17}/><strong>{groupTitle(group)}</strong>
    <small data-ready={present}>{status==="saved"?"Сохранён в Windows":status==="session"?"До выхода":"Нет ключа"}</small></header>
    <p>{group==="v2"?"Haiku 5.5, GLM 5.4 и GPT-6 Luna":"GLM 5.3 Flash и Haiku 5.5. Luna может отклонять запросы Studio."}</p>
    {(!present||edit)?
      <form onSubmit={e=>{e.preventDefault();void run("verify",{key:entry.trim(),save:persist})}}>
        <input type="password" name={"nyx-"+group} autoComplete="off" aria-label={"Ключ "+groupTitle(group)}
          maxLength={512} value={entry} placeholder="Вставьте API-ключ Nyxos" disabled={!!busy} onChange={e=>type(e.target.value)}/>
        <label><input type="checkbox" checked={persist} onChange={e=>save(e.target.checked)}/>Запомнить в Windows</label>
        {present&&!persist&&status==="saved"&&<small>После выхода снова будет действовать сохранённый ключ.</small>}
        <footer><button className="primary" disabled={!!busy||entry.trim().length<12}>{busy===group?"Проверяю…":present?"Проверить и заменить":"Подключить"}</button>
        {present&&<button type="button" disabled={!!busy} onClick={()=>{show(false);type("")}}>Отмена</button>}</footer>
      </form> : confirm ? <footer><span>Удалить ключ этой группы?</span><button disabled={!!busy} onClick={()=>run("delete")}>Удалить</button><button onClick={()=>ask(false)}>Отмена</button></footer>:
      <footer>
        <button disabled={!!busy} onClick={()=>run("verify")}><Check size={15}/>{busy===group?"Проверяю…":"Проверить"}</button>
        <button disabled={!!busy} onClick={()=>show(true)}>Заменить</button>
        {status==="session"&&<button disabled={!!busy} onClick={()=>run("verify",{persist:true})}>Запомнить</button>}
        <button aria-label={"Удалить ключ "+groupTitle(group)} disabled={!!busy} onClick={()=>ask(true)}><Trash2 size={15}/></button>
      </footer>}
    {notes[group]&&<small role="status">{notes[group]}</small>}
  </section>
}

export function ApiSettings({api}:{api:Accounts}){
  const {state:s,busy,error,act}=api;
  const [forget,confirm]=useState(false);
  if(!s)return <p role="status">{error||"Читаю настройки…"}</p>;
  return <div className="api-page">
    <section className="api-heading"><h2>Ключи Nyxos</h2>
      <p>Для каждой группы нужен свой ключ. Проверка запрашивает список моделей без генерации. Для локального подбора ключ не нужен.</p>
    </section>
    {s.slots.legacy!=="empty"&&<section className="api-card">
      <strong>Ключ из прошлой версии</strong>
      <p>Определите группу, чтобы перенести ключ без повторного ввода. Пока есть отдельные ключи, прежний не используется.</p>
      <footer><button disabled={!!busy} onClick={()=>act("verify",{slot:"legacy"})}>Определить группу и перенести</button>
      <button disabled={!!busy} onClick={()=>forget?act("delete",{slot:"legacy"}):confirm(true)}>{forget?"Подтвердить удаление":"Удалить"}</button>
      {forget&&<button onClick={()=>confirm(false)}>Отмена</button>}</footer>
    </section>}
    <div className="api-pair"><Slot group="v2" api={api}/><Slot group="v3" api={api}/></div>
    {error&&<p role="alert" className="warn">{error}</p>}
    <section className="api-card">
      <header><Network size={18}/><strong>Какой ключ использовать</strong></header>
      <p>Выбор действует в планировщике, помощнике, критике и генераторе сигналов. Если подключена одна подходящая группа, Studio использует её.</p>
      {(Object.keys(models) as Model[]).map(id=>{
        const m=models[id], both=id==="claude-haiku-5-5"||id==="gpt-6-luna";
        const route=s.routes[id]?.[0];
        return <div key={id} className="api-model">
          <div><b>{m.title}</b><small>Ввод ${m.input} · вывод ${m.output} за 1 млн токенов</small></div>
          {both&&s.routes[id].length>1?<div role="group" aria-label={"Ключ для "+m.title} className="model-switch">
            {(["v2","v3"] as const).map(g=><button key={g} disabled={!!busy} aria-pressed={s.prefer[id]===g} onClick={()=>act("configure",{model:id,group:g})}>{groupTitle(g)}</button>)}
          </div>:<strong>{route?groupTitle(route):"Нужен "+groupTitle(s.prefer[id])}</strong>}
        </div>
      })}
      <label><input type="checkbox" checked={s.backup} disabled={!!busy} onChange={e=>act("configure",{backup:e.target.checked})}/><ShieldCheck size={17}/>Умный резерв</label>
      <p>При отказе маршрута 403 или отсутствии модели 404 один раз попробовать ту же модель на втором ключе. После таймаута, проблем с балансом, лимита запросов или ошибки ответа повторов нет. Расход токенов в группах может различаться.</p>
    </section>
    {s.events.length>0&&<section className="api-card"><strong>Последние запросы за сеанс</strong>
      {s.events.map((x,i)=><div key={i} className="api-event"><small>{new Date(x.at*1000).toLocaleTimeString("ru")}</small>{models[x.model].title} · {groupTitle(x.group)}
        <span>{x.retry?"Резерв · ":""}{x.state==="ok"?"Ответ получен":x.state==="reserve"?"Переход на резерв":x.state==="error"?"Ошибка":("HTTP "+x.state)}</span></div>)}
    </section>}
  </div>
}
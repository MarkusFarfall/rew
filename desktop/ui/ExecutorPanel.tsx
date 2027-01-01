import {useEffect,useState} from "react"
import {call} from "./api"
import {job as webJob} from "./webJob"

type Job={id:string,task:string,state:string,note:string,model:string,limit:number,spent:number,held:number,charges?:(number|null)[],used:number,path:string,stop?:string,checks:{width:number,ok:boolean}[]}
type Status={models:string[],reserve:number,busy:boolean,job?:Job}
const names:Record<string,string>={ready:"Подготовка",calling:"Запрос к модели",checking:"Проверка в Edge",paused:"Пауза",offline:"Нет связи с моделью",question:"Нужно уточнение",cancelled:"Отменено",done:"Проверки пройдены",exhausted:"Лимит исчерпан",invalid:"Неверный ответ",unknown:"Расход не подтверждён",conflict:"Конфликт файлов"}
const money=(n:number)=>"$"+(n/1000000).toFixed(6)
export function ExecutorPanel({open,settings}:{open:(root:string)=>void,settings:()=>void}){
 const [status,show]=useState<Status>(),[error,warn]=useState(""),[busy,wait]=useState(false)
 const [task,write]=useState(""),[answer,reply]=useState(""),[model,select]=useState(""),[limit,setLimit]=useState(3),[consent,agree]=useState(false)
 const [image,preview]=useState(""),[rendering,render]=useState(false)
 const j=status?.job
 useEffect(()=>preview(""),[j?.path,j?.id])
 async function inspect(root:string,width:number){
   render(true);warn("");preview("")
   try{
     const shot=await webJob("preview",{root,width,height:width===390?844:900})
     preview(shot.image)
   }catch(e){warn(String(e))}
   finally{render(false)}
 }
 const active=j&&!["done","cancelled","exhausted","invalid","unknown","conflict"].includes(j.state)
 useEffect(()=>{
   if(busy)return
   let alive=true,timer=0
   async function refresh(){
    try{
     const s=await call<Status>("executor",{op:"status"})
     if(alive&&s){show(s);if(s.busy)timer=window.setTimeout(refresh,1200)}
    }catch(e){if(alive)warn(String(e))}
   }
   void refresh()
   return ()=>{alive=false;clearTimeout(timer)}
 },[busy])
 async function send(op:string){
   wait(true);warn("")
   try{
    show(await call<Status>("executor",op==="start"?{op,task,model,limit,consent,reserve:status?.reserve}:{op,id:j?.id,answer}))
    agree(false);reply("")
   }catch(e){warn(String(e))}
   finally{wait(false)}
 }
 return <details className="wp executor-panel" style={{marginBottom:14}} onToggle={e=>{if(e.currentTarget.open&&!busy)void send("status")}}>
  <summary>Встроенный исполнитель · HTML {j&&" · "+names[j.state]}</summary>
  {error&&<p role="alert">{error}</p>}
  {j&&<>
   <p><strong>{j.task}</strong> · {j.model}</p>
   <p>Запросы {j.used} из {j.limit} · оценка {money(j.spent)} {j.held>0&&" · резерв "+money(j.held)}</p>
   {!!j.charges?.length&&<details><summary>Расход по запросам</summary>
    {j.charges.map((cost,index)=><p key={index}>№ {index+1} · {cost===null?"неизвестно":money(cost)}</p>)}
   </details>}
   <p role="status">{j.note} {j.checks.map(c=><span key={c.width}> · {c.width} px {c.ok?"✓":"✕"}</span>)}</p>
   {j.path&&<><code>{j.path}</code>
    <div className="wp-row">
     {[390,1440].map(width=><button key={width} disabled={rendering||status?.busy} onClick={()=>inspect(j.path,width)}>Снимок {width} px</button>)}
     <button disabled={status?.busy} onClick={()=>open(j.path)}>Выбрать для новой задачи</button>
    </div>
    {rendering&&<p>Загружаю страницу в Edge…</p>}
    {image&&<div className="wp-preview"><img src={"data:image/png;base64,"+image} alt="Снимок созданной страницы"/></div>}
   </>}
   {j.state==="question"&&<input placeholder="Ваш ответ без секретов" maxLength={400} value={answer} onChange={e=>reply(e.target.value)}/>}
   {active&&<div className="wp-row">
    {status?.busy?<button disabled={busy||!!j.stop} onClick={()=>send("pause")}>Пауза</button>:
     <button disabled={busy||(j.state==="question"&&!answer.trim())} onClick={()=>send("resume")}>Продолжить</button>}
    <button disabled={busy||j.stop==="cancelled"} onClick={()=>send("cancel")}>Отменить</button>
   </div>}
   {status?.busy&&<p>Пауза и отмена сохраняют уже созданные файлы. Начатый запрос может быть оплачен.</p>}
  </>}
  {status&&!active&&!status.busy&&<>
   <p>Создаёт отдельный сайт в новой папке и проверяет его на ширине 390 и 1440 px. Без установки пакетов, команд и доступа к другим проектам.</p>
   {!status.models.length?<button onClick={settings}>Настроить API и модели</button>:<>
    <textarea aria-label="Задание исполнителю" rows={3} style={{width:"100%"}} maxLength={1200} placeholder="Опишите страницу и поведение кнопок" value={task} onChange={e=>{write(e.target.value);agree(false)}}/>
    <div className="wp-row">
     <select aria-label="Модель исполнителя" value={model} onChange={e=>{select(e.target.value);agree(false)}}>
      <option value="">Выберите модель</option>{status.models.map(m=><option key={m}>{m}</option>)}
     </select>
     <label>До <select value={limit} onChange={e=>{setLimit(Number(e.target.value));agree(false)}}>{[1,2,3,4,5,6].map(n=><option key={n}>{n}</option>)}</select> запросов</label>
    </div>
    <label><input type="checkbox" checked={consent} onChange={e=>agree(e.target.checked)}/>Разрешаю передать задание, уточнения и результаты проверок в Nyxos и запустить созданную страницу в Edge. Расчётный бюджет {money(limit*status.reserve)}. Итог зависит от тарифа.</label>
    <button className="primary" disabled={busy||rendering||!status.models.includes(model)||!consent||!task.trim()} onClick={()=>send("start")}>Создать и проверить сайт</button>
   </>}
  </>}
 </details>
}

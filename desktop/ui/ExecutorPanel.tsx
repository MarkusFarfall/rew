import {useEffect,useState} from "react"
import {call} from "./api"
import {job as webJob} from "./webJob"

type Job={id:string,task:string,state:string,note:string,model:string,limit:number,spent:number,held:number,charges?:(number|null)[],used:number,path:string,stop?:string,checks:{width:number,ok:boolean}[]}
type Status={models:string[],reserve:number,busy:boolean,job?:Job}
const names:Record<string,string>={ready:"Подготовка",calling:"Запрос к модели",checking:"Проверка в Edge",paused:"Пауза",offline:"Нет связи с моделью",question:"Нужно уточнение",cancelled:"Отменено",done:"Проверки пройдены",exhausted:"Лимит исчерпан",invalid:"Неверный ответ",unknown:"Расход не подтверждён",conflict:"Конфликт файлов"}
const money=(n:number)=>"$"+(n/1000000).toFixed(6)
export function ExecutorPanel({open,settings,tasks,talk}:{tasks:{project:string,title?:string}[],talk:(id:string)=>void,open:(root:string)=>void,settings:()=>void}){
 const [status,show]=useState<Status>(),[error,warn]=useState(""),[busy,wait]=useState(false)
 const [task,write]=useState(""),[answer,reply]=useState(""),[model,select]=useState(""),[limit,setLimit]=useState(3),[consent,agree]=useState(false)
 const [image,preview]=useState(""),[rendering,render]=useState(false)
 const [mode,modeSet]=useState("html"),[file,pick]=useState("main.js"),[scenario,define]=useState("")
 const [grants,list]=useState<{id:string,root:string,edit:boolean}[]>([]),[project,bind]=useState("")
 const [history,archive]=useState<Job[]>([]),[target,direct]=useState(""),[forget,confirmRemoval]=useState("")
 const editor=["blender","unity","babylon"].includes(mode)?mode:undefined
 const j=status?.job
 const auto=(editor||mode==="web"||scenario.trim())?"claude-haiku-5-5":"glm-5.3-flash"
 const preferred=status?.models.includes(auto)?auto:status?.models[0]
 async function log(op="history",id=""){
   wait(true);warn("")
   try{
    if(op!=="history")await call("executor",{op,id,target})
    archive(await call<Job[]>("executor",{op:"history"}))
    confirmRemoval("")
    if(op==="share")talk(target)
   }catch(e){warn(String(e))}finally{wait(false)}
 }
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
    const start=op==="start"
    const requirements=start&&!editor&&scenario.trim()?JSON.parse(scenario):[]
    show(await call<Status>("executor",start?{op,task,model,limit,consent,reserve:status?.reserve,
      requirements,editor,share:mode!=="html",project:mode==="web"?project:undefined,file}:{op,id:j?.id,answer}))
    if(op==="status")list((await call("web",{op:"grants"})||[]).filter((x:{edit:boolean})=>x.edit))
    if(start)archive([])
    agree(false);reply("")
   }catch(e){warn(String(e))}
   finally{wait(false)}
 }
 return <details className="wp executor-panel" style={{marginBottom:14}} onToggle={e=>{if(e.currentTarget.open&&!busy)void send("status")}}>
  <summary>Встроенный исполнитель {j&&" · "+names[j.state]}</summary>
  {error&&<p role="alert">{error}</p>}
  <div className="wp-row"><button disabled={busy} onClick={()=>history.length?archive([]):log()}>{history.length?"Скрыть историю":"История запусков"}</button>
   {!!history.length&&<select aria-label="Диалог для отчёта" value={target} onChange={e=>direct(e.target.value)}>
   <option value="">Выберите диалог</option>{tasks.map(t=><option key={t.project} value={t.project}>{t.title||t.project}</option>)}</select>}
  </div>
  {history.map(h=><details key={h.id}>
   <summary>{names[h.state]} · {h.task.slice(0,70)} · {money(h.spent)}</summary>
   <p>{h.task}</p><p>{h.note}</p>{h.path&&<code>{h.path}</code>}
   {["done","cancelled","exhausted","invalid","unknown","conflict"].includes(h.state)&&<div className="wp-row">
    <button disabled={!target||busy} onClick={()=>log("share",h.id)}>Передать отчёт в диалог</button>
    <button disabled={busy} onClick={()=>forget===h.id?log("forget",h.id):confirmRemoval(h.id)}>{forget===h.id?"Подтвердить удаление записи":"Удалить запись без файлов"}</button>
   </div>}
  </details>)}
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
   {status?.busy&&<p>Пауза и отмена действуют после текущего шага. Успешная правка сохранится. Начатый запрос может быть оплачен.</p>}
  </>}
  {status&&!active&&!status.busy&&<>
   <label>Режим<select value={mode} onChange={e=>{modeSet(e.target.value);agree(false);define("")}}>
    <option value="html">Новый HTML</option><option value="web">Правка Web / Vite / Three.js</option>
    {["blender","unity","babylon"].map(x=><option key={x} value={x}>Анализ сцены · {x}</option>)}</select></label>
   {mode==="web"?<>
    <p>Только активная сессия с разрешением на правку. Для Vite запустите сервер. Укажите клиентский файл без секретов до 8700 байт. Неудачная пробная правка откатится.</p>
    <select aria-label="Доступ к проекту" value={project} onChange={e=>{bind(e.target.value);agree(false)}}>
     <option value="">Выберите задачу Web</option>{grants.map(g=><option key={g.id} value={g.id}>{g.id} · {g.root}</option>)}</select>
    <input aria-label="Файл проекта" value={file} onChange={e=>{pick(e.target.value);agree(false)}}/>
   </>:editor?<p>Мост должен быть запущен. Только чтение сведений о сцене и повторная сверка. Без изменения объектов.</p>:
    <p>Отдельный сайт в новой папке. Проверка в Edge на ширине 390 и 1440 px.</p>}
   {!editor&&<details open={mode==="web"}><summary>Мои проверки · {mode==="web"?"обязательно":"по желанию"}</summary>
    <p>Задайте ожидаемые результаты в JSON. Сценарий выполнится на обеих ширинах вместо предложенного моделью.</p>
    <textarea aria-label="Сценарий проверки" rows={4} placeholder={'[{"op":"click","selector":"button"},{"op":"text","selector":"output","value":"1"}]'} value={scenario} onChange={e=>{define(e.target.value);agree(false)}}/>
   </details>}
   {!status.models.length?<button onClick={settings}>Настроить API и модели</button>:<>
    <textarea aria-label="Задание исполнителю" rows={3} style={{width:"100%"}} maxLength={1200} placeholder="Опишите страницу и поведение кнопок" value={task} onChange={e=>{write(e.target.value);agree(false)}}/>
    <div className="wp-row">
     <select aria-label="Модель исполнителя" value={model} onChange={e=>{select(e.target.value);agree(false)}}>
      <option value="">Выберите модель</option><option value="auto">Авто · {preferred}</option>{status.models.map(m=><option key={m}>{m}</option>)}
     </select>
     <label>До <select value={limit} onChange={e=>{setLimit(Number(e.target.value));agree(false)}}>{[1,2,3,4,5,6].map(n=><option key={n}>{n}</option>)}</select> запросов</label>
    </div>
    <label><input type="checkbox" checked={consent} onChange={e=>agree(e.target.checked)}/>Разрешаю передать задание, уточнения и проверки в Nyxos{editor?" вместе со сведениями о сцене и именами объектов.":mode==="web"?" вместе с содержимым файла, применить правки и запустить сайт в Edge.":" и запустить созданную страницу в Edge."} Расчётный бюджет {money(limit*status.reserve)}. Итог зависит от тарифа.</label>
    <button className="primary" disabled={busy||rendering||(model!=="auto"&&!status.models.includes(model))||!consent||!task.trim()||(mode==="web"&&(!project||!file.trim()||!scenario.trim()))} onClick={()=>send("start")}>{editor?"Проверить сцену":mode==="web"?"Исправить и проверить":"Создать и проверить сайт"}</button>
   </>}
  </>}
 </details>
}

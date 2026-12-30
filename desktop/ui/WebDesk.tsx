import {useState,useEffect,useRef} from "react"
import {Monitor, Smartphone, Tablet, RefreshCw, ArrowUpRight, Undo2, Plus, Globe, X, Maximize2, History} from "lucide-react"
import {call} from "./api"
import {job} from "./webJob"
import {type Project} from "./WebProject"

import "./webDesk.css"
import {LiveWeb} from "./LiveWeb"

type Grant={environment?:boolean,id:string,root:string,url:string,edit:boolean}
type Event={id:string,ts:number,kind:string,state:string,files:string[],viewport?:number[],shot:boolean,ok?:boolean,error?:string,original?:string,conflicts:string[],failures:string[]}
type Photo={image:string,report:{viewport:number[],issues:{detail:string}[],performance?:{scene?:Record<string,number>}},label:string,source?:string}
const types:Record<string,string>={exec:"Команда проекта",deps:"Зависимости",run:"Скрипт npm",server:"Сервер",check:"Проверка",apply:"Изменения",restore:"Откат",build:"Сборка",link:"Модель"}
const sizes=[[390,844],[768,1024],[1440,900]]
const moment=(ts:number)=>new Date(ts*1000).toLocaleString("ru",{day:"numeric",month:"short",hour:"2-digit",minute:"2-digit"})
const fail=(x:Event)=>x.state==="error"||x.state==="unknown"||x.ok===false||!!x.conflicts?.length
const name=(path:string)=>path.split(/[\\/]/).pop()
export function WebDesk({tasks,draft,create,talk,change}:{change:(root:string,url:string)=>void;tasks:{project:string,title?:string}[],draft?:Project,create:()=>void,talk:(id:string)=>void}){
 const [grants,set]=useState<Grant[]>([]),[key,select]=useState("default"),[error,warn]=useState(""),[loaded,ready]=useState(false)
 useEffect(()=>{let active=true;call("web",{op:"grants"}).then(v=>{if(active)set(v)}).catch(e=>warn(String(e))).finally(()=>ready(true));return()=>{active=false}},[])
 const all=draft?[{id:"",root:draft.root,url:draft.url,environment:draft.environment,edit:false},...grants]:grants
 const current=all.find(g=>g.id===key)||grants.find(g=>g.root===draft?.root)||all[0]
 return <section className="wd">
  <div className="wd-bar"><Globe size={18}/>{current?<select aria-label="Выбрать веб-проект" value={current.id} onChange={e=>select(e.target.value)}>{all.map(g=><option key={g.id} value={g.id}>{!g.id?"Черновик":tasks.find(t=>t.project===g.id)?.title||g.id} · {name(g.root)}</option>)}</select>:<strong>Web и Three.js</strong>}<button onClick={create}><Plus/>Новая задача</button></div>
  {error&&<p role="alert">{error}</p>}
  {current?<Board key={current.id+current.root} change={url=>change(current.root,url)} project={current} talk={talk}/>:loaded&&<div className="wd-empty"><Monitor size={36}/><h2>Подключите первый проект</h2><p>Откройте папку, клонируйте репозиторий или начните с шаблона Three.js. Здесь появятся снимки, проверки и история правок.</p><button className="primary" onClick={create}>Подключить проект <ArrowUpRight/></button></div>}
 </section>
}
function Board({project:p,talk,change}:{change:(url:string)=>void;project:Grant,talk:(id:string)=>void}){
 const [site,display]=useState(false)
 const [events,list]=useState<Event[]>([]),[error,warn]=useState(""),[notice,say]=useState(""),[busy,wait]=useState(""),[size,resize]=useState(2)
 const [photo,show]=useState<Photo>(),[before,pin]=useState<Photo>(),[target,confirm]=useState<Event>(),[live,follow]=useState(!!p.id),[syncError,sync]=useState("")
 const modal=useRef<HTMLDialogElement>(null),[path,route]=useState("/")
 const seen=useRef(""),lock=useRef(false),serial=useRef(0)
 async function run(label:string,fn:()=>Promise<void>){
  if(lock.current)return
  lock.current=true;wait(label);warn("");say("")
  try{await fn()}catch(e){warn(String(e))}finally{lock.current=false;wait("")}
 }
 async function snap(x:Event){
  const r=await job("snapshot",{id:p.id,job:x.id})
  show({...r,source:x.id,label:x.id+" · "+moment(x.ts)})
  seen.current=x.id
 }
 useEffect(()=>{
  if(!p.id)return
  const generation=++serial.current
  let timer:number
  async function refresh(){
   if(!lock.current&&!document.hidden)try{
    const rows:Event[]=await job("timeline",{id:p.id})
    if(generation!==serial.current)return
    sync("");list(rows)
    const latest=rows.find(v=>v.shot)
    if(!site&&live&&latest&&seen.current!==latest.id&&!lock.current)await run("Получаю кадр",()=>snap(latest))
   }catch(e){if(generation===serial.current)sync(String(e))}
   if(generation===serial.current)timer=window.setTimeout(refresh,5000)
  }
  void refresh()
  return()=>{serial.current++;clearTimeout(timer)}
 },[p.id,live,site])
 function preview(index:number){
  if(busy)return
  resize(index);follow(false)
  const [width,height]=sizes[index]
  void run("Открываю в Edge",async()=>{
   const address=p.environment?(await job("liveStatus",p)).url:p.url
   const shot=await job("preview",{root:p.root,url:address,width,height,path})
   show({...shot,label:"Локально · "+path+" · "+new Date().toLocaleTimeString()})
  })
 }
 const metrics=photo?.report.performance?.scene
 const changes=events.filter(e=>e.kind==="apply"&&e.state==="done")
 const undone=new Set(events.filter(e=>e.original&&!fail(e)).map(e=>e.original))
 const comparing=!!(before&&photo&&before!==photo&&(!before.source||before.source!==photo.source))
 const frames=comparing?[before!,photo!]:photo?[photo]:[]
 const gallery=<div className="wd-gallery">{frames.map((f,i)=><figure key={i}><img src={"data:image/png;base64,"+f.image} alt={f.label}/><figcaption>{comparing&&<b>{i?"B · ":"A · "}</b>}{f.report.viewport.join(" × ")} · {f.label}</figcaption></figure>)}</div>
 return <>
 <div className="wd-bar"><code title={p.root}>{p.root}</code>{p.id&&<button onClick={()=>talk(p.id)}>Диалог <ArrowUpRight/></button>}</div>
 <LiveWeb project={p} visible={site} display={display} change={change}/>
 <div className="wd-grid" data-site={site}><div className="wd-pane" style={site?{display:"none"}:undefined}>
 <div className="wd-tools">{sizes.map(([w,h],i)=>{const Icon=[Smartphone,Tablet,Monitor][i];return <button key={w} title={w+" × "+h} aria-pressed={!live&&size===i} disabled={!!busy} onClick={()=>preview(i)}><Icon/>{w}</button>})}
 {p.id&&<button disabled={!!busy} aria-pressed={live} title="Показывать последний снимок агента" onClick={()=>{seen.current="";follow(!live)}}>Авто</button>}
 {photo&&<button aria-label="Развернуть снимки" onClick={()=>modal.current?.showModal()}><Maximize2/></button>}</div>
 <form className="wd-tools" onSubmit={e=>{e.preventDefault();preview(size)}}><input aria-label="Путь страницы" value={path} onChange={e=>route(e.target.value)} placeholder="/catalog"/><button disabled={!!busy}><RefreshCw/>Проверить</button></form>
 {syncError&&<p role="alert">История недоступна. Повторим через 5 секунд. {syncError}</p>}
 {busy&&<p role="status">{busy}…</p>}{error&&<p role="alert">{error}</p>}{notice&&<p role="status">{notice}</p>}
 {photo?<>{gallery}<div className="wd-tools"><button onClick={()=>pin(before?undefined:photo)}>{before?"Убрать сравнение":"Сравнить с другим кадром"}</button>{before&&!comparing&&<small>Кадр закреплён. Выберите другой в истории или проверьте страницу.</small>}</div>
 {!!photo.report.issues.length&&<p role="alert">{photo.report.issues.slice(0,3).map(i=>i.detail).join(" · ")}</p>}
 {metrics&&<div className="wd-stats">{Object.entries({fps:"FPS",frameMs:"мс / кадр",triangles:"треугольников",calls:"вызовов отрисовки",textures:"текстур",geometries:"геометрий"}).map(([k,label])=>metrics[k]!=null&&<span key={k}><strong>{metrics[k].toLocaleString("ru")}</strong>{label}</span>)}</div>}</>:<div className="wd-empty"><Monitor size={32}/><strong>Предпросмотр страницы</strong><p>Выберите размер окна.{p.id&&" В режиме «Авто» здесь появится последний снимок агента."}</p></div>}
 <small>Чистый профиль Edge · без отправки критику. Показатели относятся к тестовому окну.</small>
 </div>
 <div className="wd-pane"><div className="wd-tools"><History size={16}/><strong>История</strong><small>Правки · {changes.length}</small></div>
 {target&&<div className="wd-confirm"><b>Отменить {target.id}?</b><p>Вернутся предыдущие версии файлов. Созданные этой правкой файлы будут удалены.</p>{target.files.map(f=><code key={f}>{f}</code>)}
 <div className="wd-tools"><button disabled={!!busy} onClick={()=>confirm(undefined)}>Отмена</button><button disabled={!!busy} onClick={()=>void run("Проверяю файлы",async()=>{
 const r=await job("undo",{id:p.id,job:target.id})
 confirm(undefined);pin(undefined);show(undefined);follow(false)
 say(r.restored?"Правка отменена. Проверьте страницу.":"Проверьте конфликты · "+r.conflicts.join(", "))
 list(await job("timeline",{id:p.id}))
 })}>Откатить</button></div></div>}
 <div className="wd-feed">{!events.length&&<p>{p.id?"Ожидаем первую операцию":"Скопируйте задание и подключите агента, чтобы появилась история."}</p>}
 {events.map(x=><article key={x.id} data-error={fail(x)}><small>{moment(x.ts)} · {x.state==="running"?"В работе":fail(x)?"Проверить":types[x.kind]||x.kind}</small>
 {x.shot?<button aria-pressed={photo?.source===x.id} disabled={!!busy} onClick={()=>{display(false);follow(false);void run("Открываю снимок",()=>snap(x))}}>{x.viewport?.join(" × ")} · {x.id}</button>:<b>{x.original||x.id}</b>}
 {x.files.map(f=><code key={f}>{f}</code>)}
 {x.kind==="apply"&&p.edit&&x.state==="done"&&!undone.has(x.id)&&<button disabled={!!busy} onClick={()=>confirm(x)}><Undo2/>Отменить правку</button>}
 {fail(x)&&<small>{x.error||[...x.failures,...x.conflicts].join(", ")}</small>}</article>)}</div>
 </div></div>
 <dialog ref={modal} className="wd-modal"><button aria-label="Закрыть" onClick={()=>modal.current?.close()}><X/></button>{gallery}</dialog>
 </>
}

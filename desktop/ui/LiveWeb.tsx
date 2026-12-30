import {useEffect,useRef,useState} from "react"
import {ArrowUpRight, Maximize2, Minimize2, Play, RefreshCw, Square, Images, MonitorPlay} from "lucide-react"
import {job} from "./webJob"

type Server={kind:"vite"|"next"|"static"|"external";url:string;owned:boolean;offline?:boolean;generation?:number;server?:number;needsBind?:boolean;modules?:boolean}
type Target={environment?:boolean;id:string;root:string;url:string}
const names={static:"HTML · Three.js",next:"Next.js",vite:"Vite",external:"Внешний сервер"}
function locationFor(base:string,path:string){
 if(!/^http:\/\/(127\.0\.0\.1|localhost):[0-9]{4,5}$/.test(base)||!/^\/(?!\/)/.test(path)||/[\\\x00-\x1f]/.test(path))
  throw Error("Укажите путь от корня сайта, например /catalog")
 const url=new URL(path,base)
 if(url.origin!==base)throw Error("Откройте страницу этого проекта")
 return url.href
}

export function LiveWeb({project,visible,display,change}:{project:Target;visible:boolean;display:(v:boolean)=>void;change:(url:string)=>void}){
 const [output,result]=useState("")
 const [server,set]=useState<Server>(),[error,warn]=useState(""),[busy,wait]=useState("")
 const [trusted,trust]=useState(false),[expanded,expand]=useState(false),[auto,follow]=useState(true)
 const [path,edit]=useState("/"),[route,go]=useState("/"),[nonce,reload]=useState(0)
 const lock=useRef(false),serial=useRef(0),seen=useRef(0)
 const {root,id,url}=project
 const fields={root,id,url}
 const watch=!!project.environment
 const dismissed=useRef(false)
 const lastAuto=useRef("")
 async function status(){
  const ticket=++serial.current
  const next:Server=await job("liveStatus",fields)
  if(ticket!==serial.current)return
  if(next.url)locationFor(next.url,"/")
  const identity=next.url?next.url+"#"+(next.server??""):""
  const changed=!!server?.url&&(server.url!==next.url||server.server!==next.server)
  if(watch&&next.owned&&next.url&&!dismissed.current&&(lastAuto.current!==identity||changed)){
   display(true);warn("")
  }else if(visible&&changed){
   display(false);expand(false);warn("Сервер остановлен или изменился. Откройте сайт заново.")
  }
  if(auto&&visible&&next.generation!==undefined&&next.generation!==seen.current)reload(v=>v+1)
  lastAuto.current=identity
  seen.current=next.generation||0
  set(next)
  return next
 }
 useEffect(()=>{
  let active=true,timer:number
  async function poll(){
   try{if(!lock.current&&!document.hidden)await status()}
   catch(e){if(active&&!lock.current){warn(String(e));display(false);expand(false)}}
   if(active&&(visible||watch))timer=window.setTimeout(poll,visible?1600:3000)
  }
  void poll()
  return()=>{active=false;serial.current++;clearTimeout(timer)}
 },[root,id,url,visible,auto,watch])
 useEffect(()=>{
  if(!expanded)return
  const close=(e:KeyboardEvent)=>{if(e.key==="Escape")expand(false)}
  window.addEventListener("keydown",close)
  return()=>window.removeEventListener("keydown",close)
 },[expanded])
 async function run(label:string,fn:()=>Promise<void>){
  if(lock.current)return
  lock.current=true;serial.current++;wait(label);warn("")
  try{await fn()}catch(e){warn(String(e))}finally{wait("");lock.current=false}
 }
 const framework=server?.kind==="next"||server?.kind==="vite"
 const expected={...fields,expected:server?.url,server:server?.server}
 function open(){
  void run(framework&&!server?.url&&!server?.modules?"Устанавливаю зависимости и запускаю сервер":"Подключаю сайт",async()=>{
   if(!server?.url){
    if(framework)await job("develop",{root,trusted})
    else await job("start",{root})
   }
   const next=await status()
   if(!next?.url)throw Error("Не удалось подключиться к серверу")
   locationFor(next.url,path)
   if(next.owned&&next.kind!=="static")change(next.url)
   dismissed.current=false;go(path);display(true)
  })
 }
 function close(){display(false);expand(false)}
 return <section className="wl" data-wide={expanded&&visible}>
  <div className="wd-tools">
   <strong><i data-on={!!server?.url}/>{server?names[server.kind]:"Локальный сервер"}</strong>
   {server?.url&&<code>{server.url}</code>}
   {!visible?<button className="primary" disabled={!!busy||!server||(!server.url&&framework&&!trusted)} onClick={open}>
    {server?.url?<MonitorPlay/>:<Play/>}{server?.url?"Открыть сайт":framework&&!server?.modules?"npm ci и запуск":"Запустить сервер"}</button>:
    <button onClick={()=>{dismissed.current=true;close()}}><Images/>{id?"К снимкам":"Скрыть сайт"}</button>}
   {server?.owned&&<button disabled={!!busy} onClick={()=>void run("Останавливаю",async()=>{
    await job("liveStop",expected);close();if(framework)change("");set({...server,url:"",owned:false,needsBind:false,modules:framework})
   })}><Square/>Остановить сервер</button>}
  </div>
  {watch&&!server?.url&&<small>Когда агент запустит сервер, сайт откроется здесь автоматически.</small>}
  {server?.offline&&!server.url&&<small>Прежний адрес недоступен. Можно запустить сервер из папки проекта.</small>}
  {framework&&<div className="wd-tools">
   <label><input type="checkbox" checked={trusted} onChange={e=>trust(e.target.checked)}/> Доверяю коду проекта на этом ПК</label>
   {(server?.modules||server?.owned)&&<button disabled={!trusted||!!busy||(server?.owned&&server.kind==="next")} title={server?.owned&&server.kind==="next"?"Сначала остановите Next.js":"Проверить сборку для публикации"} onClick={()=>void run("Собираю проект",async()=>{
     result("")
     const build=await job("bundle",{root,trusted})
     if(!build.ok)throw Error(build.diagnosis||"Ошибка сборки")
     result(build.output)
   })}>Собрать проект</button>}
   {!server?.url&&!server?.modules&&<small>Нужны Node.js и package-lock.json. Установка через npm ci без скриптов.</small>}
   {output&&<small role="status">Последняя сборка · {output}</small>}
  </div>}
  {server?.needsBind&&<div className="wd-tools"><small>У агента другой адрес.</small><button disabled={!!busy} onClick={()=>void run("Обновляю адрес",async()=>{await job("rebind",{root,id,url:server.url});await status()})}>Подключить задачу к серверу</button></div>}
  {busy&&<small role="status">{busy}…</small>}
  {error&&<p role="alert">{error} <button disabled={!!busy} onClick={()=>void run("Проверяю",async()=>{await status()})}>Обновить статус</button></p>}
  {visible&&server?.url?<><form className="wd-tools" onSubmit={e=>{e.preventDefault();void run("Обновляю",async()=>{
   locationFor(server.url,path);go(path);reload(v=>v+1)
  })}}>
   <input aria-label="Путь сайта" value={path} onChange={e=>edit(e.target.value)} placeholder="/catalog"/>
   <button title="Перезагрузить страницу" aria-label="Перезагрузить страницу"><RefreshCw/></button>
   <button type="button" disabled={!!busy} onClick={()=>void run("Открываю",async()=>{
    locationFor(server.url,path);await job("liveBrowser",{...expected,path})
   })}>В браузере<ArrowUpRight/></button>
   <button type="button" aria-label={expanded?"Свернуть сайт":"Развернуть сайт"} onClick={()=>expand(!expanded)}>{expanded?<Minimize2/>:<Maximize2/>}</button>
  </form>
  <iframe key={nonce} title="Живой сайт" src={locationFor(server.url,route)} sandbox="allow-scripts allow-same-origin allow-forms allow-pointer-lock" referrerPolicy="no-referrer"/>
  <div className="wd-tools">{server.kind==="static"&&<label><input type="checkbox" checked={auto} onChange={e=>follow(e.target.checked)}/> Обновлять при правках</label>}<small>Если сайт запрещает встраивание, откройте его в браузере.</small></div></>:
  <small>Живой просмотр запускает страницу с доступом к сети. Открывайте только доверенные проекты.</small>}
 </section>
}

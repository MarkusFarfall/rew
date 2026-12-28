import {useEffect,useRef,useState} from "react"
import {createPortal} from "react-dom"
import {X,Paperclip,FolderPlus,Search,Check,Eye,RefreshCw,File,FileArchive,FileText,Box,Image as Picture} from "lucide-react"
import {call,folders} from "./api"
import "./attachments.css"
type Row={name:string,group:string,modified:number,size:number}
const path=(r:Row)=>[r.group,r.name].filter(Boolean).join("/")
const short=(f:string)=>f.replace(/^([a-f\d]{9})[a-f\d]{40,}([a-f\d]{5}\.)/i,"$1…$2")
const kind=(n:string)=>/\.(png|jpe?g|webp|gif|bmp)$/i.test(n)?1:/\.(blend|fbx|glb|gltf|obj|stl)$/i.test(n)?2:/\.(txt|md|json|cs|py|log|csv|xml)$/i.test(n)?3:/\.(zip|7z|rar)$/i.test(n)?4:0
const icons=[File,Picture,Box,FileText,FileArchive]
const size=(n:number)=>n<1048576?Math.ceil(n/1024)+" КБ":(n/1048576).toFixed(1)+" МБ"
const leaf=(n:string)=>n.split(/[\\/]/).pop()!
function Thumb({r}:{r:Row}){
const el=useRef<HTMLSpanElement>(null),[src,set]=useState("")
const Icon=icons[kind(r.name)]
useEffect(()=>{
 if(kind(r.name)!==1)return
 let alive=true
 const ob=new IntersectionObserver(([e])=>{if(e.isIntersecting){
 ob.disconnect()
 call("preview",{name:r.name,group:r.group,thumb:true}).then(v=>alive&&set(v.image)).catch(()=>{})
 }})
 ob.observe(el.current!)
 return ()=>{alive=false;ob.disconnect()}
},[r.name,r.group,r.modified])
return <span className="att-thumb" ref={el}>{src?<img src={src} alt=""/>:<Icon/>}</span>
}
export function Attachments({value,commit,active,renderTrigger,imagesOnly=false}:{imagesOnly?:boolean,value:string[],commit:(v:string[])=>void,active:boolean,renderTrigger?:(open:()=>void)=>React.ReactNode}){
 const dlg=useRef<HTMLDialogElement>(null)
 const [open,show]=useState(false),[rows,list]=useState<Row[]>([]),[chosen,pick]=useState<string[]>([]),[search,filter]=useState(""),[group,scope]=useState("*"),[type,format]=useState(-1),[sort,order]=useState("recent"),[only,selected]=useState(false),[page,move]=useState(0),[error,say]=useState(""),[busy,wait]=useState(false),[incoming,ask]=useState<string[]>([]),[preview,display]=useState<{row:Row,image?:string,text?:string}>()
 const seq=useRef(0)
 const reset=()=>{move(0);filter("");scope("*");format(-1);selected(false)}
 async function reload(target?:string){
 const stamp=++seq.current
 try{
 const all=await call<Row[]>("files")
 if(stamp!==seq.current)return
 list(all);say("")
 if(target){
 const row=all.find(r=>path(r)===target)
 if(row)void inspect(row)
 else say("Вложения больше нет в обменнике. Уберите его или выберите другой файл.")
 }
 }catch(e){if(stamp===seq.current)say(String(e))}
 }
 useEffect(()=>{
 if(!open)return
 const tick=()=>{if(!document.hidden&&!busy)void reload()}
 const id=setInterval(tick,5000)
 window.addEventListener("focus",tick)
 return ()=>{clearInterval(id);window.removeEventListener("focus",tick)}
 },[open,busy])
 function start(){reset();show(true);pick(value);ask([]);display(undefined);void reload()}
 function close(){if(busy)return;seq.current++;show(false);dlg.current?.close()}
 useEffect(()=>{if(open)dlg.current?.showModal()},[open])
 useEffect(()=>{
 if((!active&&!open)||!window.__TAURI__?.event)return
 const off=window.__TAURI__.event.listen("tauri://drag-drop",({payload})=>{if(!busy&&payload.paths?.length){if(!open)start();display(undefined);ask(payload.paths)}})
 return ()=>{void off.then(fn=>fn())}
 },[active,open,busy,value])
 const results=rows.filter(r=>(!imagesOnly||/\.(png|jpe?g|webp)$/i.test(r.name))&&(!only||chosen.includes(path(r)))&&(group==="*"||r.group===group||(!!group&&r.group.startsWith(group+"/")))&&(type<0||kind(r.name)===type)&&path(r).toLowerCase().includes(search.trim().toLowerCase())).sort((a,b)=>sort==="name"?a.name.localeCompare(b.name,"ru",{numeric:true}):sort==="size"?b.size-a.size:b.modified-a.modified)
 const current=Math.min(page,Math.max(0,Math.ceil(results.length/36)-1)),visible=results.slice(current*36,current*36+36)
 function toggle(n:string){pick(prev=>prev.includes(n)?prev.filter(f=>f!==n):[...prev,n])}
 async function inspect(row:Row){
 const ticket=++seq.current
 display({row})
 if(![1,3].includes(kind(row.name)))return
 try{const v=await call("preview",{group:row.group,name:row.name});if(ticket===seq.current)display({row,...v})}catch(e){if(ticket===seq.current)say(String(e))}
 }
 async function add(){
 wait(true);say("")
 try{
 if(imagesOnly&&!incoming.every(s=>/\.(png|jpe?g|webp)$/i.test(s)))throw Error("Для проверки подходят PNG, JPEG и WebP")
 const targets:string[]=await call("import",{group:"references",paths:incoming,unique:true})
 ask([]);reset();selected(true)
 for(let i=0;i<240;i++){
 const all:Row[]=await call("files")
 list(all)
 const ready=targets.filter(n=>all.some(r=>path(r)===n))
 pick(prev=>[...new Set([...prev,...ready])])
 if(ready.length===targets.length)return
 await new Promise(resolve=>setTimeout(resolve,500))
 }
 say("Не все файлы скопированы. Обновите список и проверьте папку референсов.")
 }catch(e){say(String(e))}finally{wait(false)}
 }
 return <div className={renderTrigger?"":"att-wrap"}>
 {renderTrigger?renderTrigger(start):<>
 <div className="att-strip"><button onClick={start}><Paperclip/>Прикрепить файлы</button>
 {!value.length?<span>или перетащите их сюда</span>:<><button onClick={()=>{start();selected(true)}}>Вложено · {value.length}</button><button onClick={()=>commit([])}>Снять все</button></>}</div>
 {!!value.length&&<div className="att-chips">{value.map(n=><div key={n} title={n}><button onClick={()=>{reset();show(true);pick(value);ask([]);display(undefined);void reload(n)}}><Paperclip/>{short(leaf(n))}</button><button aria-label={"Убрать "+n} onClick={()=>commit(value.filter(f=>f!==n))}><X/></button></div>)}</div>}
 </>}
 {open&&createPortal(<dialog className="att-modal" ref={dlg} onCancel={e=>{e.preventDefault();if(preview)display(undefined);else close()}} onClick={e=>{if(e.target===dlg.current)close()}}>
 <div className="att-shell">
 <div className="att-bar"><h2>{imagesOnly?"Кадры для проверки":"Вложения задачи"}</h2><button disabled={busy} onClick={async()=>{try{ask(await call("pick")||[]);display(undefined)}catch(e){say(String(e))}}}><FolderPlus/>С компьютера</button>
 <button aria-label="Обновить список" onClick={()=>void reload()}><RefreshCw/></button><button disabled={busy} aria-label="Закрыть" onClick={close}><X/></button></div>
 {!!error&&<div role="alert">{error}</div>}
 {!!incoming.length&&<div className="att-bar"><span>Скопировать в общий обменник · {incoming.length} · {leaf(incoming[0])}</span><button disabled={busy} onClick={add}>Добавить</button><button disabled={busy} onClick={()=>ask([])}>Отмена</button></div>}
 {preview?<div className="att-view"><button onClick={()=>display(undefined)}>← К выбору</button><p>{path(preview.row)} · {size(preview.row.size)}</p>
 {preview.image?<img src={preview.image} alt={preview.row.name}/>:preview.text!=null?<pre>{preview.text}</pre>:<button onClick={()=>call("open",{group:preview.row.group}).catch(e=>say(String(e)))}>Открыть папку</button>}
 <button aria-pressed={chosen.includes(path(preview.row))} onClick={()=>toggle(path(preview.row))}>{chosen.includes(path(preview.row))?"Убрать из выбора":"Выбрать файл"}</button></div>:<>
 <div className="att-bar"><label><Search/><input placeholder="Найти по имени или пути" value={search} onChange={e=>{filter(e.target.value);move(0)}}/></label>
 <select aria-label="Папка" value={group} onChange={e=>{scope(e.target.value);move(0)}}><option value="*">Все папки</option>{Object.entries(folders).map(([v,n])=><option key={v} value={v}>{n}</option>)}</select>
 <select aria-label="Порядок" value={sort} onChange={e=>{order(e.target.value);move(0)}}><option value="recent">Новые сверху</option><option value="name">По имени</option><option value="size">По размеру</option></select></div>
 <div className="att-bar att-tabs">{!imagesOnly&&["Все","Изображения","3D","Текст","Архивы"].map((n,i)=><button key={i} aria-pressed={!only&&type===(i||-1)} onClick={()=>{selected(false);format(i||-1);move(0)}}>{n}</button>)}
 <button aria-pressed={only} onClick={()=>{reset();selected(true)}}>Выбрано · {chosen.length}</button></div>
 <div className="att-scroll" key={current+search+group+type+only+sort}>
 {!visible.length&&<div className="att-empty"><Paperclip/><p>{rows.length?"Нет подходящих файлов":"Обменник пуст"}</p><button onClick={reset}>Сбросить фильтры</button></div>}
 {visible.map(r=>{const n=path(r),on=chosen.includes(n);return <div key={n} className="att-row" data-picked={on}>
 <button title={n} aria-pressed={on} onClick={()=>toggle(n)}><span className="att-tick">{on&&<Check/>}</span><Thumb r={r}/><span className="att-name"><b>{short(r.name)}</b><span>{folders[r.group]||r.group} · {size(r.size)}</span></span><time>{new Date(r.modified*1000).toLocaleDateString("ru",{day:"numeric",month:"short"})}</time></button>
 <button title={"Подробнее · "+r.name} onClick={()=>inspect(r)}><Eye/></button></div>})}</div>
 <div className="att-bar att-page"><span>Найдено · {results.length}</span>{results.length>36&&<><button disabled={!current} onClick={()=>move(current-1)}>←</button>{current+1} / {Math.ceil(results.length/36)}<button disabled={(current+1)*36>=results.length} onClick={()=>move(current+1)}>→</button></>}
 <button onClick={()=>pick([...new Set([...chosen,...visible.map(path)])])}>Выбрать страницу</button></div></>}
 <div className="att-bar att-foot"><button disabled={!chosen.length} onClick={()=>pick([])}>Снять выбор</button>
 <span>{busy?"Копирование…":size(rows.filter(r=>chosen.includes(path(r))).reduce((n,r)=>n+r.size,0))}</span>
 <button onClick={close} disabled={busy}>Отмена</button><button disabled={busy||!!incoming.length} className="primary" onClick={()=>{commit(chosen);close()}}>Готово · {chosen.length}</button></div></div></dialog>,document.body)}
 </div>
}

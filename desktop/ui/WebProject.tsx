import {useState} from "react"
import {Globe, FolderOpen, Plus, Monitor, Smartphone, ChevronDown, Unplug, ShieldCheck} from "lucide-react"
import {call} from "./api"
import type {WebTarget} from "../../src/webMethods"
import "./webProject.css"

export type Project=WebTarget & {root:string,url:string}
type Git={branch:string,head:string,changes:string[],clean:boolean,tree:string,files:{path:string,sha:string}[]}
type Shot={image:string,report:{ok:boolean,elapsedMs:number,issues:{kind:string,detail:string}[]}}
export async function job(op:string,options:object){
 const {key}=await call("web",{op,...options})
 for(;;){
   await new Promise(resolve=>setTimeout(resolve,350))
   const r=await call("web",{op:"poll",key})
   if(!r.pending)return r.value
 }
}
export function WebProject({project:p,set}:{project?:Project,set:(v?:Project)=>void}){
 const [error,warn]=useState(""),[busy,wait]=useState(""),[repo,link]=useState(""),[branch,setBranch]=useState(""),[shot,show]=useState<Shot>(),[git,review]=useState<Git>(),[msg,note]=useState(""),[info,tell]=useState(""),[access,list]=useState<(Project & {id:string})[]>([])
 const [trusted,trust]=useState(false),[started,bind]=useState(""),[route,go]=useState("/"),[selected,choose]=useState<string[]>([])
 const framework=p?.stack.some(k=>k==="vite"||k==="next")
 const [events,log]=useState<{id:string,status:string,issues:number,files:number,ts:number}[]>([])
 async function run(label:string,fn:()=>Promise<void>){
   wait(label);warn("");tell("")
   try{await fn()}catch(e){warn(String(e))}finally{wait("")}
 }
 function update(v:Partial<Project>){set({...p!,...v});show(undefined);review(undefined);tell("")}
 async function open(op:string){
   const root=op==="open"?await call("pick_search"):undefined
   if(op==="open"&&!root)return
   const r=await job(op,{root,url:repo.trim(),branch:branch.trim()})
   set({root:r.root,url:"",edit:op==="new"||op==="three",input:false,build:false,stack:r.stack,blender:false})
   if(r.branch)tell("Открыта ветка "+r.branch);setBranch("");link("");review(undefined);show(undefined);trust(false);bind("");go("/");choose([])
 }
 function check(width:number){
   void run("Проверяю страницу в Edge",async()=>{show(undefined);show(await job("preview",{root:p!.root,url:p!.url,width,path:route}))})
 }
 async function permissions(){list(await call("web",{op:"grants"}))}
 return <details className="wp" onToggle={e=>{if(e.currentTarget.open)void permissions().catch(e=>warn(String(e)))}}>
  <summary><Globe size={17}/>Web {p?.blender?"+ Blender":"и Three.js"}<small>{p?p.root.split(/[\\/]/).pop():"Подключить проект"}</small><ChevronDown size={15}/></summary>
  <fieldset disabled={!!busy}>
  {!p?<><div className="wp-row"><button onClick={()=>run("Читаю папку",()=>open("open"))}><FolderOpen/>Открыть папку</button><button onClick={()=>run("Создаю проект",()=>open("new"))}><Plus/>Новый HTML</button><button onClick={()=>run("Готовлю сцену",()=>open("three"))}><Plus/>Three.js</button></div>
   <details><summary>Клонировать с GitHub</summary><div className="wp-row"><input aria-label="Репозиторий" value={repo} placeholder="https://github.com/owner/repo" onChange={e=>link(e.target.value)}/><input aria-label="Ветка" value={branch} placeholder="Ветка · по умолчанию" onChange={e=>setBranch(e.target.value)}/><button disabled={!repo.trim()} onClick={()=>run("Клонирую в Workspace",()=>open("clone"))}>Клонировать</button></div></details></>:
  <><div className="wp-row"><strong>{p.stack.join(" · ")}</strong><button onClick={()=>run("Отсоединяю проект",async()=>{if(started)await job("halt",{root:p.root});set();bind("");trust(false);show(undefined);review(undefined);choose([])})}>Отсоединить</button></div>
  <code>{p.root}</code>
  {framework&&<div className="wp-server">
    <strong>{p.stack.includes("next")?"Next.js":"Vite"} · локальный сервер</strong>
    <p>Запуск выполняет код проекта на этом ПК. Установка использует npm ci без скриптов и требует package-lock.json. Существующие зависимости сохраняются.</p>
    <label><input type="checkbox" checked={trusted} onChange={e=>trust(e.target.checked)}/>Доверяю коду этой папки</label>
    <div className="wp-row">
      <button disabled={!trusted||!!started} onClick={()=>run("Устанавливаю зависимости",async()=>{const res=await job("install",{root:p.root,trusted});if(!res.ok)throw Error(res.diagnosis);tell("Зависимости установлены")})}>Установить зависимости</button>
      {started?<button onClick={()=>run("Останавливаю сервер",async()=>{await job("halt",{root:p.root});bind("");update({url:""})})}>Остановить сервер</button>:
      <button disabled={!trusted} onClick={()=>run("Запускаю сервер",async()=>{const s=await job("launch",{root:p.root,trusted});bind(s.url);update({url:s.url});tell("Запущен за "+s.ms+" мс")})}>Запустить сервер</button>}
    </div>
  </div>}
  <label>Локальный адрес<input value={p.url} readOnly={!!started} placeholder="Авто · index.html из папки" onChange={e=>update({url:e.target.value})}/></label>
  <label>Страница<input value={route} placeholder="/catalog" onChange={e=>{go(e.target.value);show(undefined)}}/></label>
  <p>Для запущенного приложения укажите адрес вида http://localhost:5173. Проверка открывает чистый Edge и блокирует внешнюю сеть.</p>
  <p>При включённом критике выбранные для проверки снимки и сводка действий могут отправляться в Nyxos. Используйте тестовые данные.</p>
  <div className="wp-row"><button onClick={()=>check(1280)}><Monitor/>Проверить</button><button onClick={()=>check(390)}><Smartphone/>390 px</button></div>
  {shot&&<div className="wp-preview"><img alt="Снимок проверки" src={"data:image/png;base64,"+shot.image}/><b>{shot.report.ok?"Ошибок при открытии не найдено":"Найдены проблемы"} · {shot.report.elapsedMs} мс</b>{shot.report.issues.slice(0,5).map((x,i)=><code key={i}>{x.kind} · {x.detail}</code>)}</div>}
  <label><input type="checkbox" checked={p.blender} onChange={()=>update({blender:!p.blender})}/>Создать или доработать модели в Blender</label>
  <label><input type="checkbox" checked={p.edit} onChange={()=>update({edit:!p.edit,build:false})}/>Разрешить агенту запись в эту папку</label>
  <label><input type="checkbox" checked={p.input} onChange={()=>update({input:!p.input})}/>Разрешить тестовый ввод и запросы к серверу</label>
  {p.edit&&framework&&<label><input type="checkbox" checked={p.build} onChange={()=>update({build:!p.build})}/>Разрешить агенту запускать сборку доверенного проекта на ПК</label>}
  <p><ShieldCheck/>Только для доверенного проекта без секретов. Агент увидит исходники и снимки. Доступ выдаётся при копировании задания и сохраняется для продолжения этой задачи.</p>
  <button onClick={()=>call("open",{group:"agent"}).catch(e=>warn(String(e)))}>Показать mcp-agent-v12.21.zip для вложения</button>
  <details><summary>Git · проверить изменения</summary>
   <button onClick={()=>run("Читаю Git",async()=>review(await job("git",{root:p.root})))}>Обновить статус</button>
   {git&&<><code>{git.branch} · {git.head.slice(0,12)}</code><pre>{git.changes.join("\n")||"Нет локальных изменений"}</pre>
   {p.root.match(/[\\/]Repo-[a-f0-9]{10}$/)&&(!git.clean?<><p>Отметьте изменённые файлы. Перед коммитом проверьте весь индекс выше, включая файлы, добавленные ранее.</p>
   {git.files.map(f=><label key={f.path}><input type="checkbox" checked={selected.includes(f.path)} onChange={e=>choose(e.target.checked?[...selected,f.path]:selected.filter(x=>x!==f.path))}/>{f.path}</label>)}
   <button disabled={!git.files.some(f=>selected.includes(f.path))} onClick={()=>run("Проверяю хеши",async()=>{review(await job("stage",{root:p.root,branch:git.branch,head:git.head,files:git.files.filter(f=>selected.includes(f.path))}));choose([])})}>Добавить выбранные в индекс</button><input value={msg} placeholder="Название коммита" onChange={e=>note(e.target.value)}/><button disabled={!msg.trim()} onClick={()=>run("Сохраняю коммит",async()=>review(await job("commit",{root:p.root,branch:git.branch,head:git.head,tree:git.tree,message:msg})))}>Коммит из индекса</button></>:<button onClick={()=>run("Сверяю ветку",async()=>{const r=await job("push",{root:p.root,branch:git.branch,head:git.head});tell(r.confirmed?"Удалённый коммит подтверждён":r.unchanged?"Сервер не обновил ветку. Проверьте права и защиту. Коммит сохранён локально.":"Отправка не подтверждена. Проверьте историю Git.")})}>Отправить {git.head.slice(0,8)} в origin/{git.branch}</button>)}</>}
  </details></>}
  <button onClick={()=>run("Обновляю доступ",permissions)}>Обновить список задач</button>
  {!!access.length&&<details onToggle={e=>{if(e.currentTarget.open)void permissions().catch(e=>warn(String(e)))}}><summary>Выданный доступ · {access.length}</summary>
   {access.map(x=><div key={x.id}><code>{x.id} · {x.root}</code>{p&&started&&p.root===x.root&&<button onClick={()=>run("Обновляю адрес",async()=>{await job("rebind",{root:p.root,url:started,id:x.id});tell("Адрес сервера обновлён для этой задачи")})}>Подключить к новому порту</button>}<button onClick={()=>run("Загружаю журнал",async()=>log(await call("web",{op:"activity",id:x.id})))}>Последние операции</button><button onClick={()=>run("Отключаю",async()=>{await call("web",{op:"revoke",id:x.id});await permissions()})}><Unplug/>Отозвать доступ</button></div>)}</details>}
  {events.map(x=><code key={x.id}>{new Date(x.ts*1000).toLocaleTimeString()} · {x.id} · {x.status}{x.issues?" · замечаний "+x.issues:""}{x.files?" · файлов "+x.files:""}</code>)}
  </fieldset>
  {(busy||info)&&<p role="status">{busy||info}</p>}{error&&<p role="alert">{error}</p>}
 </details>
}

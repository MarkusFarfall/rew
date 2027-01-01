import {useEffect,useState} from "react"
import {FolderOpen, Plus, Monitor, Smartphone, Unplug, ShieldCheck} from "lucide-react"
import {call} from "./api"
import type {WebTarget} from "../../src/webMethods"
import {job} from "./webJob"
import {LiveWeb} from "./LiveWeb"
import "./webProject.css"

export type Project=WebTarget & {root:string,url:string}
type Git={branch:string,head:string,changes:string[],clean:boolean,tree:string,files:{path:string,sha:string}[]}
type Shot={image:string,report:{ok:boolean,elapsedMs:number,issues:{kind:string,detail:string}[]}}
export function WebProject({project:p,set,active}:{active:boolean;project?:Project,set:(v?:Project)=>void}){
 const [error,warn]=useState(""),[busy,wait]=useState(""),[repo,link]=useState(""),[branch,setBranch]=useState(""),[shot,show]=useState<Shot>(),[git,review]=useState<Git>(),[msg,note]=useState(""),[info,tell]=useState(""),[access,list]=useState<(Project & {id:string})[]>([])
 const [site,display]=useState(false),[route,go]=useState("/"),[selected,choose]=useState<string[]>([])
 useEffect(()=>{void permissions().catch(e=>warn(String(e)))},[])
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
   const autonomous=op==="empty"
   set({root:r.root,url:"",environment:autonomous,commands:autonomous,edit:autonomous||["new","three","vite"].includes(op),input:autonomous,build:autonomous,stack:r.stack,blender:false})
   if(r.branch)tell("Открыта ветка "+r.branch);setBranch("");link("");review(undefined);show(undefined);display(false);go("/");choose([])
 }
 function check(width:number){
   void run("Проверяю страницу в Edge",async()=>{show(undefined);const address=p!.environment?(await job("liveStatus",{root:p!.root,url:p!.url})).url:p!.url;show(await job("preview",{root:p!.root,url:address,width,path:route}))})
 }
 async function permissions(){list(await call("web",{op:"grants"}))}
 return <div className="wp">
  <fieldset disabled={!!busy}>
  {!p?<><button className="primary" onClick={()=>run("Создаю рабочую папку",()=>open("empty"))}><Plus/>Новый проект для агента</button>
   <p>Пустая папка с автономной разработкой. Агент выберет стек, установит пакеты и запустит сайт. Агент сможет запускать программы с вашими правами Windows, включая доступ за пределами папки.</p>
   <div className="wp-row"><button onClick={()=>run("Читаю папку",()=>open("open"))}><FolderOpen/>Открыть папку</button><button onClick={()=>run("Создаю проект Vite",()=>open("vite"))}><Plus/>Vite + npm</button><button onClick={()=>run("Создаю проект",()=>open("new"))}><Plus/>Новый HTML</button><button onClick={()=>run("Готовлю сцену",()=>open("three"))}><Plus/>Three.js</button></div>
   <details><summary>Клонировать с GitHub</summary><div className="wp-row"><input aria-label="Репозиторий" value={repo} placeholder="https://github.com/owner/repo" onChange={e=>link(e.target.value)}/><input aria-label="Ветка" value={branch} placeholder="Ветка · по умолчанию" onChange={e=>setBranch(e.target.value)}/><button disabled={!repo.trim()} onClick={()=>run("Клонирую в Workspace",()=>open("clone"))}>Клонировать</button></div></details></>:
  <><div className="wp-row"><strong>{p.stack.join(" · ")}</strong><button onClick={()=>run("Отсоединяю проект",async()=>{const state=await job("liveStatus",{root:p.root,url:""});if(state.owned)await job("liveStop",{root:p.root,expected:state.url,server:state.server});set();display(false);show(undefined);review(undefined);choose([])})}>Отсоединить</button></div>
  <code>{p.root}</code>
  <label><input type="checkbox" checked={!!p.environment} onChange={e=>update({environment:e.target.checked,commands:e.target.checked,edit:e.target.checked,input:e.target.checked,build:e.target.checked})}/>Автономная разработка</label>
  {p.environment&&<p>Агент сможет изменять файлы, устанавливать любые зависимости, запускать программы, сервер и сборку. Команды работают с вашими правами Windows и могут затронуть файлы вне проекта. Доверяйте только проверенному агенту и проекту.</p>}
  {active&&<LiveWeb key={p.root} project={{...p,id:""}} visible={site} display={display} change={url=>update({url})}/>}
  {framework&&!p.environment&&!p.url&&<p>Для проверки агентом запустите сервер выше или укажите адрес ниже.</p>}
  <details><summary>Свой localhost и проверка снимком</summary>
  <label>Локальный адрес<input value={p.url} readOnly={site} placeholder="http://localhost:5173" onChange={e=>update({url:e.target.value})}/></label>
  <label>Страница<input value={route} placeholder="/catalog" onChange={e=>{go(e.target.value);show(undefined)}}/></label>
  <p>Для запущенного приложения укажите адрес вида http://localhost:5173. Проверка открывает чистый Edge и блокирует внешнюю сеть.</p>
  <div className="wp-row"><button onClick={()=>check(1280)}><Monitor/>Проверить</button><button onClick={()=>check(390)}><Smartphone/>390 px</button></div>
  {shot&&<div className="wp-preview"><img alt="Снимок проверки" src={"data:image/png;base64,"+shot.image}/><b>{shot.report.ok?"Ошибок при открытии не найдено":"Найдены проблемы"} · {shot.report.elapsedMs} мс</b>{shot.report.issues.slice(0,5).map((x,i)=><code key={i}>{x.kind} · {x.detail}</code>)}</div>}
  </details>
  <label><input type="checkbox" checked={p.blender} onChange={()=>update({blender:!p.blender})}/>Создать или доработать модели в Blender</label>
  {!p.environment&&<label><input type="checkbox" checked={p.edit} onChange={()=>update({edit:!p.edit,build:false})}/>Разрешить агенту запись в эту папку</label>}
  <p>Настройки доступа применятся при копировании нового задания. Для существующей задачи используйте «Выданный доступ». Критик может отправлять снимки и сводку действий в Nyxos. Используйте тестовые данные.</p>
  {!p.environment&&<details><summary>Доступ агента{p.build?" · сборка":""}{p.input?" · тестовый ввод":""}</summary>
  <label><input type="checkbox" checked={p.input} onChange={()=>update({input:!p.input})}/>Разрешить тестовый ввод и запросы к серверу</label>
  {p.edit&&framework&&<label><input type="checkbox" checked={p.build} onChange={()=>update({build:!p.build})}/>Разрешить агенту запускать сборку доверенного проекта на ПК</label>}
  <p><ShieldCheck/>Только для доверенного проекта без секретов. Агент увидит исходники и снимки. Доступ выдаётся при копировании задания и сохраняется для продолжения этой задачи.</p>
  </details>}
  <button onClick={()=>call("open",{group:"agent"}).catch(e=>warn(String(e)))}>Показать mcp-agent-v12.25.zip для вложения</button>
  <details><summary>Git · проверить изменения</summary>
   <button onClick={()=>run("Читаю Git",async()=>review(await job("git",{root:p.root})))}>Обновить статус</button>
   {git&&<><code>{git.branch} · {git.head.slice(0,12)}</code><pre>{git.changes.join("\n")||"Нет локальных изменений"}</pre>
   {p.root.match(/[\\/]Repo-[a-f0-9]{10}$/)&&(!git.clean?<><p>Отметьте изменённые файлы. Перед коммитом проверьте весь индекс выше, включая файлы, добавленные ранее.</p>
   {git.files.map(f=><label key={f.path}><input type="checkbox" checked={selected.includes(f.path)} onChange={e=>choose(e.target.checked?[...selected,f.path]:selected.filter(x=>x!==f.path))}/>{f.path}</label>)}
   <button disabled={!git.files.some(f=>selected.includes(f.path))} onClick={()=>run("Проверяю хеши",async()=>{review(await job("stage",{root:p.root,branch:git.branch,head:git.head,files:git.files.filter(f=>selected.includes(f.path))}));choose([])})}>Добавить выбранные в индекс</button><input value={msg} placeholder="Название коммита" onChange={e=>note(e.target.value)}/><button disabled={!msg.trim()} onClick={()=>run("Сохраняю коммит",async()=>review(await job("commit",{root:p.root,branch:git.branch,head:git.head,tree:git.tree,message:msg})))}>Коммит из индекса</button></>:<button onClick={()=>run("Сверяю ветку",async()=>{const r=await job("push",{root:p.root,branch:git.branch,head:git.head});tell(r.confirmed?"Удалённый коммит подтверждён":r.unchanged?"Сервер не обновил ветку. Проверьте права и защиту. Коммит сохранён локально.":"Отправка не подтверждена. Проверьте историю Git.")})}>Отправить {git.head.slice(0,8)} в origin/{git.branch}</button>)}</>}
  </details></>}
  <details onToggle={e=>{if(e.currentTarget.open)void permissions().catch(e=>warn(String(e)))}}><summary>Выданный доступ · {access.length}</summary>
   <button onClick={()=>run("Обновляю доступ",permissions)}>Обновить список задач</button>
   {access.map(x=><div key={x.id}><code>{x.id} · {x.root}{x.commands?' · Команды разрешены':''}</code>{p&&p.url&&p.root===x.root&&<button onClick={()=>run("Обновляю адрес",async()=>{await job("rebind",{root:p.root,url:p.url,id:x.id});tell("Адрес сервера обновлён для этой задачи")})}>Подключить к новому порту</button>}<button onClick={()=>run("Загружаю журнал",async()=>log(await call("web",{op:"activity",id:x.id})))}>Последние операции</button><button onClick={()=>run("Отключаю",async()=>{await call("web",{op:"revoke",id:x.id});await permissions()})}><Unplug/>Отозвать доступ</button></div>)}</details>
  {events.map(x=><code key={x.id}>{new Date(x.ts*1000).toLocaleTimeString()} · {x.id} · {x.status}{x.issues?" · замечаний "+x.issues:""}{x.files?" · файлов "+x.files:""}</code>)}
  </fieldset>
  {(busy||info)&&<p role="status">{busy||info}</p>}{error&&<p role="alert">{error}</p>}
 </div>
}

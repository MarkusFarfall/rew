import {continuation} from "./continuation"
import {useEffect,useRef,useState} from "react"
import {Copy,PlugZap} from "lucide-react"
import {call,Status} from "./api"
import {brief} from "../../src/tasks"

export function Resume({id,ready,done=false,report}:{id:string,ready:boolean,done?:boolean,report?:string}){
 const [busy,wait]=useState(false),[note,say]=useState("")
 const [preview,show]=useState("")
 const generation=useRef(0)
 useEffect(()=>()=>{generation.current++},[id])
 async function resume(){
 const stamp=++generation.current
 wait(true);say("");show("")
 try{
 let s=await call<Status>("status")
 if(stamp!==generation.current)return
 if(!s.active){say("Запускаю мост…");await call("start")}
 const end=Date.now()+45000
 while(!s.active||!s.address){
 if(stamp!==generation.current)return
 say(s.tunnelPending?"Проверяю доступность адреса Cloudflare…":"Жду адрес моста…")
 await new Promise(r=>setTimeout(r,700))
 s=await call<Status>("status")
 if((!s.active||!s.address)&&Date.now()>end)throw Error(s.tunnelPending?"Cloudflare ещё недоступен. Проверка продолжается в фоне. Повторите копирование после подключения.":"Мост не получил адрес. Откройте «Обзор» и проверьте подключение и журнал.")
 }
 if(stamp!==generation.current)return
 const activity=s.monitor?.runs?.find(r=>r.task===id)
 if(activity?.busy)throw Error("Сейчас выполняется команда. Проверьте результат до продолжения.")
 const latest=await call("continuation",{id})
 if(!latest.data.spec?.history)throw Error("У задачи нет сохранённых настроек сессии.")
 if(latest.data.state==="done")throw Error("Задача завершена. Создайте новую по результату.")
 const next=continuation(latest,report)
 const text=brief({...latest.data.spec,paid:false},id,"{{BRIDGE_CONNECT}}",false,true,next)
 if(stamp!==generation.current)return
 await call("copy",{text,connect:true})
 if(stamp!==generation.current)return
 show(next)
 say("Скопировано для нового чата · версия "+latest.rev+(s.address.startsWith("http://127.")?" · Адрес доступен только на этом ПК. Для удалённого агента нужен туннель.":" · Вставьте в приватный чат."))
 }catch(e){if(stamp===generation.current)say(String(e))}finally{if(stamp===generation.current)wait(false)}
 }
 return <div className="resume-control"><button className="primary" disabled={busy||done} onClick={resume}>{ready?<Copy/>:<PlugZap/>}{done?"Задача завершена":busy?"Подключение…":report?"Продолжить с отчётом":ready?"Продолжить в чате":"Запустить мост и продолжить"}</button>
 {busy&&<button onClick={()=>{generation.current++;wait(false);say("Ожидание отменено. Мост не остановлен.")}}>Отмена</button>}
 {note&&<p role="status">{note}</p>}
 {preview&&<details style={{width:"100%"}}><summary>Что передано следующему агенту</summary>
 <div style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere",maxHeight:320,overflow:"auto"}}>{preview}</div></details>}</div>
}

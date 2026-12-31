import {useEffect,useRef,useState} from "react";
import {createPortal} from "react-dom";
import {usePlanner} from "../../src/Planner";
import {initial,specification,readOnlyRequest,studioTask,Settings} from "../../src/tasks";
import {guideText} from "../../src/library";
import {sensitive} from "../../src/nyx";
import {call} from "./api";

export function DialoguePlanner(p:{id:string;settings?:Partial<Settings>;title:string;verified:string;next:string;initialText:string;limit:number;close:()=>void;insert:(v:string)=>void}){
 const modal=useRef<HTMLDialogElement>(null);
 useEffect(()=>{const d=modal.current!;d.showModal();return ()=>d.close()},[]);
 const [request,write]=useState(p.initialText);
 const [edit,setEdit]=useState<{source:string;text:string}>();
 const s=p.settings;
 const spec=studioTask(specification(request,{...initial,webProject:s?.webProject,engine:s?.engine??"auto",mode:s?.mode==="audit"||readOnlyRequest(request)?"audit":"edit",quality:s?.quality??initial.quality,freedom:s?.freedom??initial.freedom,paid:!!s?.paid,save:!!s?.save,web:!!s?.web}));
 const ai=usePlanner(spec,call,p.id);
 const h=ai.hints??spec.hints;
 const plan=h.plan;
 const prod=h.production;
 const generated=[request.trim(),spec.mode==="audit"&&"Только анализ. Ничего не изменяй, не запускай и не сохраняй.",prod?.text||[plan?.goal,plan?.priority,plan?.steps,plan?.strategy,plan?.scope,plan?.conflicts].filter(Boolean).join("\n")||guideText(spec.guides,s?.webProject?(s.webProject.blender?"web-blender":"web"):h.editor,spec.mode==="audit"),
   (prod?.checks||plan?.checks)&&"Проверка — "+(prod?.checks||plan?.checks),
   h.skills.length?"Навыки — "+h.skills.join(", "):"","Сохрани проверенное и текущие разрешения. Отвечай по-русски. Сохрани локализацию проекта, новый интерфейс по умолчанию на русском."].filter(Boolean).join("\n\n");
 const value=edit?.source===generated?edit.text:generated;
 const summary=[p.title,p.verified&&"Проверено — "+p.verified,p.next&&"Дальше — "+p.next].filter(Boolean).join("\n");
 return createPortal(<dialog className="dp-modal" aria-label="Задание для агента" ref={modal} onCancel={p.close}>
  <div className="newtask">
   <div className="nt-row"><b>Задание для агента</b><button onClick={p.close}>Закрыть</button></div>
   <label>Что доработать в проекте?<textarea rows={4} disabled={ai.busy} value={request} onChange={e=>write(e.target.value)}/></label>
   {summary&&<details><summary>Сводка проекта · по желанию</summary><p>{summary}</p><button disabled={ai.busy} onClick={()=>ai.appendContext(summary)}>Добавить в контекст ИИ</button></details>}
   <div className="nt-planner">{ai.panel()}</div>
   {!!request.trim()&&!ai.pending&&<label>Черновик сообщения<textarea rows={9} value={value} onChange={e=>setEdit({source:generated,text:e.target.value})}/></label>}
   <p>Заменит текст черновика. Вложения останутся. Отправка вручную.</p>
   {request.trim()&&!ai.pending&&<p role="status">{value.trim().length} / {p.limit} символов {value.trim().length>p.limit?"· Сократите текст":sensitive(value)?"· Уберите секреты":""}</p>}
   <button disabled={!request.trim()||!value.trim()||ai.pending||ai.busy||ai.containsKey||sensitive(value)||value.trim().length>p.limit} onClick={()=>p.insert(value.trim())}>Вставить в диалог</button>
  </div>
 </dialog>,document.body)
}

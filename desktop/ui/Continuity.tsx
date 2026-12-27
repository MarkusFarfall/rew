import { useState } from "react";
import { ClipboardCheck, ArrowRight, X } from "lucide-react";
import { Resume } from "./Resume";
import "./continuity.css";

export type ContinuityReport = {
  unlinked?:{id:string;text:string}[]; total:number; done:number; open:string[]; blocked:string[]; removed:string[];
  no_evidence:string[]; repeated:boolean; unanswered:number[]; uncertain:string[];
  verified:string; next:string;
};

export function Continuity({report:r,id,ready,idle,pendingReport,detailed,inspect}:{
  report:ContinuityReport; id:string; ready:boolean; idle:boolean;
  pendingReport?:boolean; detailed?:boolean; inspect?:()=>void;
}){
  const [hidden,hide]=useState("");
  const heading=r.repeated?"Три отметки без изменений":r.blocked.length?"В плане есть препятствия":
    r.open.length?"Остались пункты плана":!r.total?"Агент ещё не передал план":
    r.no_evidence.length?"Нужны подтверждения":"Сверка с планом";
  const warnings=[
    r.uncertain.length>0 && "Сначала проверьте результат незавершённых вызовов.",
    r.unanswered.length>0 && "Есть сообщения без ответа.",
    !!r.unlinked?.length && "Есть пожелания без связи с планом.",
    r.removed.length>0 && "Из плана исчезли открытые пункты.",
  ].filter(Boolean);
  const signature=JSON.stringify([idle,pendingReport,heading,r.done,r.total,r.next,warnings]);
  if(!detailed && (!idle && !pendingReport && !r.repeated || hidden===signature))return null;
  return <section className={"continuity"+(detailed?" detailed":"")} aria-label="Сверка задачи">
    <div className="continuity-title"><ClipboardCheck size={17}/>
      <b>{idle?"Пауза · проверьте состояние агента":heading}</b>
      {r.total>0 && <small>По отчёту {r.done} из {r.total}</small>}
      {!detailed && <button aria-label="Скрыть сводку" onClick={()=>hide(signature)}><X size={15}/></button>}
    </div>
    {detailed && <p>Это сверка отметок агента. Фактический результат проверьте в редакторе.</p>}
    {r.repeated && <p>План, результат и следующий шаг не менялись. Проверьте препятствие и другие задачи.</p>}
    {idle && <p>Продолжайте, только если прежний агент остановился.</p>}
    <div className="continuity-actions">
      {idle && <Resume id={id} ready={ready}/>}
      {!detailed && <button onClick={inspect}>Сверить пункты <ArrowRight size={14}/></button>}
    </div>
    {r.next && detailed && <p><b>Дальше</b> · {r.next}</p>}
    {warnings.length>0 && <p>{warnings.join(" ")}</p>}
    {detailed && ([
      ["Без связи с планом",r.unlinked?.map(x=>x.id+" · "+x.text)||[]],
      ["В работе и в очереди",r.open],["Заблокировано",r.blocked],
      ["Нет отдельной проверки",r.no_evidence],["Исчезли из плана или переименованы",r.removed],
      ["Требуют сверки",r.uncertain],["Без ответа",r.unanswered.map(n=>"#"+n)]
    ] as [string,string[]][]).map(([title,lines])=>lines.length>0&&
      <div key={title}><strong>{title}</strong><ul>{lines.map((x,i)=><li key={i}>{x}</li>)}</ul></div>)}
  </section>
}
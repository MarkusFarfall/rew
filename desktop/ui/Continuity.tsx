import { TechnicalReview, type Technical } from "./Technical";
import { useState } from "react";
import { ClipboardCheck, ArrowRight, X } from "lucide-react";
import { Resume } from "./Resume";
import "./continuity.css";

type Comparison={label:string;expected:string|number|boolean;actual:string|number|boolean;match:boolean};
export type ContinuityReport = {
  technical?:Technical;
  plan_review?:{id:string;title:string;test:string}[];
  unlinked?:{id:string;text:string}[]; total:number; done:number; open:string[]; blocked:string[]; removed:string[];
  no_evidence:string[]; repeated:boolean; unanswered:number[]; uncertain:string[];
  verified:string; next:string;
  criteria?:{id:string;title:string;test:string;state?:"verified"|"open"|"blocked"|"unproven";evidence?:string;comparisons?:Comparison[]}[];
  similar?:string; rethink?:string[];
  attempts?:{id:string;previous:string;current:string}[];
};

export function Continuity({report:r,id,ready,idle,pendingReport,detailed,inspect}:{
  report:ContinuityReport; id:string; ready:boolean; idle:boolean;
  pendingReport?:boolean; detailed?:boolean; inspect?:()=>void;
}){
  const [hidden,hide]=useState("");
  const heading=r.repeated?"Три отметки без изменений":r.blocked.length?"В плане есть препятствия":
    r.open.length?"Остались пункты плана":!r.total?"Агент ещё не передал план":
    r.no_evidence.length?"Нужны подтверждения":"Сверка с планом";
  const rethink=!!r.rethink?.length;
  const mismatches=r.criteria?.flatMap(c=>c.comparisons?.filter(x=>!x.match)??[])??[];
  const technicalRisk=Object.values(r.technical??{}).some(s=>s.stale || s.pending?.length || s.findings?.some(f=>f[0]===0));
  const warnings=[
    technicalRisk && "Проверьте замеры в разделе «Этапы». Отметка агента не снимает технические замечания.",
    !!mismatches.length && "Есть расхождения в замерах агента.",
    rethink && "Повторная проблема. Стоит проверить причину и сравнить другой способ с лучшей версией.",
    r.uncertain.length>0 && "Сначала проверьте результат незавершённых вызовов.",
    r.unanswered.length>0 && "Есть сообщения без ответа.",
    !!r.unlinked?.length && "Есть пожелания без связи с планом.",
    r.removed.length>0 && "Из плана исчезли открытые пункты.",
  ].filter(Boolean);
  const signature=JSON.stringify([idle,pendingReport,heading,r.done,r.total,r.next,warnings,mismatches]);
  if(!detailed && (!technicalRisk && !idle && !pendingReport && !rethink && !mismatches.length && !r.repeated || hidden===signature))return null;
  return <section className={"continuity"+(detailed?" detailed":"")} aria-label="Сверка задачи">
    <div className="continuity-title"><ClipboardCheck size={17}/>
      <b>{idle?"Пауза · проверьте состояние агента":heading}</b>
      {r.total>0 && <small>По отчёту {r.done} из {r.total}</small>}
      {!detailed && <button aria-label="Скрыть сводку" onClick={()=>hide(signature)}><X size={15}/></button>}
    </div>
    {detailed && <TechnicalReview scans={r.technical}/>}
    {detailed && <p>Это сверка отметок агента. Фактический результат проверьте в редакторе.</p>}
    {detailed && r.repeated && <p>План, результат и следующий шаг не менялись. Проверьте препятствие и другие задачи.</p>}
    {idle && <p>Продолжайте, только если прежний агент остановился.</p>}
    <div className="continuity-actions">
      {idle && <Resume id={id} ready={ready}/>}
      {!detailed && <button onClick={inspect} title={warnings.join("\n")}>Сверить пункты <ArrowRight size={14}/></button>}
    </div>
    {detailed && r.similar && <p><b>{r.similar}</b> · три версии одного ракурса выглядят похоже. Для мелких правок проверьте изменённый участок.</p>}
    {detailed && !!r.plan_review?.length && <details className="review-boundaries">
      <summary>Что учесть в плане · {r.plan_review.length}</summary>
      {r.plan_review.map(v=><p key={v.id}><strong>{v.title}</strong><br/>{v.test}</p>)}
    </details>}
    {detailed && !!r.criteria?.length && <div className="review-criteria">
      <strong>Как проверить результат</strong>
      <p>Предложенные проверки зависят от задачи. Отметки заполняет агент.</p>
      {r.criteria.map(c=>{
        const attempt=r.attempts?.find(a=>a.id===c.id);
        const failed=c.comparisons?.some(x=>!x.match);
        return <details key={c.id} open={attempt||failed?true:undefined} style={{padding:"7px 0",borderBottom:"1px solid var(--border)"}}>
          <summary style={{cursor:"pointer"}}>{c.title} · <span style={{color:attempt||failed?"#f6ae61":"var(--accent)"}}>{failed?"Значения расходятся":attempt?"Сменить подход":c.state==="verified"?"Есть отчёт":c.state==="open"?"В работе":c.state==="blocked"?"Препятствие":c.state==="unproven"?"Нет конкретного результата":"Предложено"}</span></summary>
          <p>{c.test}</p>
          {!!c.comparisons?.length && <table className="observed">
            <thead><tr><th>Проверка</th><th>Ожидалось</th><th>Получено</th></tr></thead>
            <tbody>{c.comparisons.map((x,i)=><tr key={i} data-match={x.match}>
              <th scope="row">{x.label}</th><td>{JSON.stringify(x.expected)}</td>
              <td>{JSON.stringify(x.actual)} <b>{x.match?"=":"≠"}</b></td>
            </tr>)}</tbody>
          </table>}
          {attempt && <p>Раньше · {attempt.previous}</p>}
          {c.evidence && <p>Сейчас · {c.evidence}</p>}
        </details>
      })}
    </div>}
    {r.next && detailed && <p><b>Дальше</b> · {r.next}</p>}
    {detailed && warnings.length>0 && <p>{warnings.join(" ")}</p>}
    {detailed && ([
      ["Без связи с планом",r.unlinked?.map(x=>x.id+" · "+x.text)||[]],
      ["В работе и в очереди",r.open],["Заблокировано",r.blocked],
      ["Нет отдельной проверки",r.no_evidence],["Исчезли из плана или переименованы",r.removed],
      ["Требуют сверки",r.uncertain],["Без ответа",r.unanswered.map(n=>"#"+n)]
    ] as [string,string[]][]).map(([title,lines])=>lines.length>0&&
      <div key={title}><strong>{title}</strong><ul>{lines.map((x,i)=><li key={i}>{x}</li>)}</ul></div>)}
  </section>
}
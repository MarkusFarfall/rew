import {useState} from "react";
import {library} from "./library";
import cards from "./skillCards.json";

type Stats={tasks:number,calls:number}&Record<string,any>;
const labels:Record<string,string>={states:"Состояние задач",guides:"Шаблоны в заданиях",skills:"Выбрано навыков",reported:"Навыки по отчётам агента",failed:"Ошибки",unknown:"Результат не подтверждён",repeat:"Повторные вызовы подряд",remarks:"Замечания критика",topics:"Темы замечаний"};
const titles:Record<string,string>={done:"Завершено",active:"Открыто",prepared:"Подготовлено",blocked:"Заблокировано",open:"Открыто",disputed:"Оспорено",resolved:"Решено",dismissed:"Снято",fixed:"Исправлено",closed:"Закрыто",other:"Прочее"};
export function QualityMemory({vault,id,add}:{vault:(a:string,b?:object)=>Promise<any>,id?:string,add:(text:string)=>void}){
 const [stats,set]=useState<Stats>(),[error,fail]=useState(false),[busy,wait]=useState(false);
 async function load(){
  wait(true);fail(false);
  try{const value=await vault("quality_memory",{id});if(typeof value?.tasks!=="number")throw Error();set(value)}
  catch{fail(true)}finally{wait(false)}
 }
 const rows=Object.keys(labels).map(k=>{
   const items=Object.entries(stats?.[k]||{}).filter(([name])=>
     k==="guides"?library.some(x=>x.id===name):["skills","reported"].includes(k)?Object.prototype.hasOwnProperty.call(cards,name):true);
   return {key:k,values:items.map(([name,n])=> (k==="guides"?library.find(x=>x.id===name)?.title:Object.prototype.hasOwnProperty.call(titles,name)?titles[name]:name)+" × "+n)};
 }).filter(x=>x.values.length);
 const checks:Record<string,string>={
  "Свет":"Проверь пересветы и читаемость теней на итоговом кадре.",
  "Материалы":"Сверь масштаб текстур и отражения вблизи и издалека.",
  "Форма":"Сравни силуэт и пропорции с референсом с двух ракурсов.",
  "Интерфейс":"Проверь обрезание подписей и доступность кнопок в узком окне.",
  "Движение":"Проверь начало, переходы и конец движения на рывки."
 };
 const tips=Object.keys(stats?.topics||{}).filter(t=>Object.prototype.hasOwnProperty.call(checks,t)).slice(0,3).map(t=>checks[t]);
 if(stats&&Object.keys(stats.unknown||{}).length)tips.push("Перед повтором операции с неизвестным исходом проверь фактическое состояние.");
 return <details className="nt-context" onToggle={e=>{if(e.currentTarget.open&&!stats&&!busy)load()}}>
  <summary>Память качества · {id?"этот проект":"история Studio"}</summary>
  <div className="nt-plan"><p>Локальная сводка по последним 100 задачам, до 2 000 вызовов на задачу. Повторы одного инструмента могут быть полезными проверками. Темы определяются по словам.</p>
  {error&&<p role="alert">Не удалось прочитать историю. Проверьте версию модуля Studio.</p>}
  {stats&&<><b>Задач {stats.tasks} · вызовов {stats.calls}</b>
    {!!tips.length&&<p><b>Проверки по истории · если применимы</b><br/>{tips.join(" ")}</p>}
    {rows.map(({key,values})=><p key={key}><b>{labels[key]}</b><br/>{values.join(" · ")}</p>)}
    {!!stats.tasks&&<button type="button" onClick={()=>add(["Статистика прошлых задач. Учти частые ошибки в проверках, не считай их дефектами текущей сцены. Применяй только уместные проверки.",...tips,
      ...rows.filter(x=>!["repeat","failed","unknown"].includes(x.key)).map(x=>labels[x.key]+" — "+x.values.slice(0,4).join(", ")),
      ...rows.filter(x=>["repeat","failed","unknown"].includes(x.key)).map(x=>labels[x.key]+" — "+Object.values(stats[x.key] as Record<string,number>).reduce((a,b)=>a+b,0))].join("\n"))}>Добавить сводку в контекст ИИ</button>}</>}
  <button type="button" disabled={busy} onClick={load}>{busy?"Читаю…":"Обновить статистику"}</button></div>
 </details>
}

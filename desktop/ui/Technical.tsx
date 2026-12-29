import { useState } from "react";
import "./technical.css";

type Finding=[number,string,string,string,number];
type Slice={axis:string;at:number;objects:string[];a:number[][];b:number[][]};
type Scan={resources?:{external:number;duplicates:number;loaded:number;unloaded:number;decoded_mib:number;limited:number};revision?:number;scene?:string;mode?:string;checked?:number;objects?:number;ms?:number;total?:number;partial?:string[];
 review?:{index:number;prior?:boolean;addressed:boolean;id:string}[];review_count?:number;delta?:{added:number;repeated:number;absent:number};
 stale?:boolean;findings?:Finding[];pending?:Finding[];section?:Slice;previous?:{total:number;revision:number;partial:boolean}};
export type Technical=Record<string,Scan>;
export const needsReview=(s:Scan)=>!!s.stale || (s.review ?
  s.review.some(v=>!v.addressed)||(s.review_count??0)>s.review.length :
  !!s.pending?.length || !!s.findings?.some(f=>f[0]===0));
const description:Record<string,string>={
 "no-input-module":"У EventSystem нет активного модуля ввода","small-decal":"Проверить чёткость маркировки",
 "ui-outside":"Кнопка за пределами Canvas","ui-clipped":"Кнопка частично за пределами Canvas",
 "canvas-group":"CanvasGroup скрывает кнопку или блокирует нажатия","no-events":"Нет активного EventSystem",
 "no-raycaster":"У Canvas нет активного GraphicRaycaster","invalid-driver":"Ошибка драйвера анимации",
 "contour":"Самопересечение контура",cross:"Пересекаются поверхности",rig:"Не задана арматура",
 "button-raycast":"У кнопки нет активной области нажатия","missing-script":"Отсутствует скрипт",animator:"Нет контроллера анимации","empty-collider":"Коллайдер без сетки",
 "no-collider":"У тела нет коллайдера","zero-ui":"Нулевая область UI",penetration:"Коллайдеры пересекаются"
};
const limits:Record<string,string>={
 "ui-toolkit":"UI Toolkit требует проверки в игре","scroll-view":"проверьте доступность после прокрутки","driver-budget":"часть драйверов", "dense-contours":"сложные контуры","dense-pair":"плотные сетки","dense-mesh":"тяжёлые объекты",
 "empty-or-dense":"пустые или тяжёлые сетки","pair-budget":"часть пар","scene-budget":"часть сцены",
 "contour-budget":"часть контуров","editor-busy":"редактор занят","edit-mode":"режим редактирования",
 "empty-scene":"нет активной геометрии","invalid-bounds":"неверные границы","contact-budget":"часть контактов"
};
export const priority=(s:string|undefined)=>({critical:0,major:1,minor:2,suggestion:3}[s||"major"]??2);
export function technicalNotes(scans?:Technical) {
 return Object.entries(scans??{}).flatMap(([key,s])=>{
  const state=s.stale?"Предыдущий замер, повторить":s.partial?.length?"Частичная проверка":"Локальный замер";
  return [key+" · "+state+" · "+(s.scene||"без имени")+" · "+(s.mode||"")+" · "+(s.total??"—")+" сигналов",
   ...(s.pending??[]).slice(0,3).map(f=>"Не перепроверено · "+f.slice(2,4).join(" ")),
   ...(s.findings??[]).slice(0,6).map(([p,k,a,b])=>"P"+p+" "+(description[k]||k)+" · "+a+(b?" / "+b:""))];
 });
}
function Diagram({slice:s}:{slice:Slice}){
 const [zoom,setZoom]=useState(false);
 const path=(lines:number[][])=>lines.map(([x,y,u,v])=>"M"+x+" "+(-y)+"L"+u+" "+(-v)).join("");
 return <figure>
   <figcaption>Сечение {s.axis} = {s.at} · единицы сцены</figcaption>
   <button type="button" className="qa-cut" aria-label="Увеличить сечение" aria-pressed={zoom} onClick={()=>setZoom(!zoom)}>
    <svg viewBox={zoom?"-50 -32 100 64":"-132 -84 264 168"} aria-hidden="true">
     <path d="M-132 0H132M0 -84V84" stroke="#36495b" strokeDasharray="3 4" fill="none"/>
     <path d={path(s.a)} stroke="#ffca73" strokeWidth={zoom?.8:1.6} fill="none"/>
     <path d={path(s.b)} stroke="#62e1c4" strokeWidth={zoom?.8:1.6} fill="none"/>
     <circle r={zoom?3:7} stroke="#ff7769" strokeWidth={zoom?.8:1.6} fill="#ff77692a"/>
    </svg>
   </button>
   <div className="qa-legend"><span>● {s.objects[0]}</span><span>● {s.objects[1]}</span></div>
   <small>Красным отмечен участок контакта. Показаны ближайшие линии сечения.</small>
 </figure>
}
function Panel({name,s,compact}:{name:string;s:Scan;compact?:boolean}){
 const rows=s.findings??[], [show,expand]=useState(false);
 const urgent=needsReview(s);
 const queue=(s.review??[]).filter(v=>!v.addressed);
 const ordered=rows.map((f,i)=>({f,entry:s.review?.find(x=>!x.prior&&x.index===i)}))
   .sort((a,b)=>Number(b.entry?.addressed===false)-Number(a.entry?.addressed===false));
 const title=s.stale?"Нужен новый замер":urgent?(queue.length?"К проверке · "+queue.length:"Нужна сверка"):s.total?(s.review?.length?"Агент пояснил замечания":"Сигналы проверки"):s.partial?.length?"Проверена часть сцены":"В проверенной области замечаний нет";
 return <details className="qa-box" open={!compact&&urgent&&!s.stale}>
   <summary><b>{name==="unity"?"Unity":"Blender"} · {s.mode||"Геометрия"}</b> <span data-urgent={urgent&&!s.stale}>{title}</span></summary>
   <div className="qa-content">
    {s.resources && s.resources.external>0 && <div>
      <b>Внешние изображения · {s.resources.external}{s.resources.limited ? "+" : ""}</b>
      <p>Загружено {s.resources.loaded} · буферы ≈ {s.resources.decoded_mib} МиБ · повторов {s.resources.duplicates}</p>
      <small>Оценка по загруженным пикселям. Повторы определены по пути и настройкам цвета и альфа-канала. Перед объединением проверьте материалы.</small>
    </div>}
    <small>{s.scene||"Без имени"} · {s.revision?"Версия "+s.revision:"Нет замера"}{s.ms!=null?" · "+s.ms+" мс":""}</small>
    {s.revision && <div className="qa-counts"><span><b>{s.objects}</b> объектов</span><span><b>{s.checked}</b> пар</span>
     <span><b>{s.previous?s.previous.total+" → ":""}{s.total}</b> сигналов</span></div>}
    {s.delta && <small>В выборке · новых {s.delta.added} · повторились {s.delta.repeated} · больше не видны {s.delta.absent}. Состав выборки может меняться.</small>}
    {!!queue.length && !s.stale && <p>До завершения агент проверит отмеченные места или объяснит, почему оставил их.</p>}
    {(s.review_count??0)>(s.review?.length??0) && <small>Приоритетная выборка из {s.review_count} сигналов. Остальные требуют отдельной проверки.</small>}
    {s.stale && <p>Данные прошлой проверки. Текущее состояние не подтверждено.</p>}
    {!!s.partial?.length && <p>Не всё проверено · {s.partial.map(l=>limits[l]||l).join(", ")}. {s.previous&&"Количество сигналов может меняться вместе с охватом."}</p>}
    {s.pending?.some((_,i)=>!s.review?.some(v=>v.prior&&v.index===i&&v.addressed)) && <p>Требуют повторной проверки · {s.pending.filter((_,i)=>!s.review?.some(v=>v.prior&&v.index===i&&v.addressed)).map(f=>f[2]+(f[3]?" / "+f[3]:"")).join(", ")}</p>}
    {s.section && <Diagram slice={s.section}/>}
    {ordered.slice(0,show?rows.length:4).map(({f:[p,kind,a,b,n],entry},i)=><div className="qa-row" key={i}>
      <b data-level={p}>P{p}</b><div>{entry && !s.stale && (entry.addressed?"Пояснено · ":"Проверить · ")}{description[kind]||kind}{kind==="small-decal"?" · короткая сторона "+n+" пикс.":kind.startsWith("ui-")?" · "+n+" ед. Canvas":kind==="contour"?" · "+n:kind==="penetration"?" · "+n/1000+" ед.":""}<code>{a}{b?" ↔ "+b:""}</code></div>
    </div>)}
    {rows.length>4 && <button type="button" onClick={()=>expand(!show)}>{show?"Свернуть список":"Ещё "+(rows.length-4)}</button>}
    {(s.total??0)>rows.length && <small>Показана выборка по приоритету. Повторяющиеся контакты сгруппированы.</small>}
    <small>{name==="unity"?"В активной сцене проверяем кнопки uGUI и 3D-коллайдеры. UI Toolkit требует отдельного теста. Доступность действий, сохранение и загрузку проверяйте в игре.":"Проверена текущая поза. Пересечение не всегда ошибка. Сверьте крепления, одежду и анатомические соединения перед правкой."}</small>
   </div>
 </details>
}
export function TechnicalReview({scans,compact}:{scans?:Technical;compact?:boolean}){
 if(!scans || !Object.keys(scans).length)return null;
 return <div className="qa-local">{!compact&&<strong>Техническая проверка · локально</strong>}
 {Object.entries(scans).map(([name,s])=><Panel key={name+"-"+s.revision} name={name} s={s} compact={compact}/>)}</div>
}

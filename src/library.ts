import data from "./library.json";
import web from "./webGuides.json";

function compile<T extends {pattern:string}>(item:T){return {...item,match:new RegExp(item.pattern,"iu")}}
export const library = [...data.map(item=>compile({...item,reference:"",source:""})),...web.map(compile)];
export const engines:Record<string,string>={web:"Web",blender:"Blender",unity:"Unity",babylon:"Babylon.js"};
export function availableFor(engine:string) {
  return library.filter(p=>engine==="auto" ? p.engine!=="web" : engine==="both" ? ["blender","unity"].includes(p.engine) : engine.split("-").includes(p.engine));
}
export function selectGuides(task:string,engine:string,manual?:string[]) {
  const pool=availableFor(engine);
  if(manual) return pool.filter(p=>manual.includes(p.id)).slice(0,5);
  const text=task.toLowerCase().replace(/ё/g,"е").split(/чтобы потом|в будущем|позже можно|later i/)[0]
    .replace(/(?:^|\s)(?:без|не нужно|не надо|не делай|without|no)\s+[^,.;\n]+/g," ");
  const matches=pool.filter(p=>p.match.test(text) && (engine!=="auto"||p.engine!=="babylon"));
  return matches.filter(p=>{
    if(p.id==="rig" && matches.some(x=>x.id==="repair") && !/с нуля|новый риг/.test(text))return false;
    if(["loop","game"].includes(p.id) && /исправ|поправ|доработ|fix|передел/.test(text))return false;
    return true;
  }).sort((a,b)=>Number(b.engine==="babylon")-Number(a.engine==="babylon")).slice(0,5);
}
export function guideText(ids:string[]|undefined,engine:string,audit:boolean) {
  const items=availableFor(engine).filter(p=>ids?.includes(p.id)).slice(0,5);
  if(!items.length)return "";
  if(engine.startsWith("web"))return items.map(p=>[p.title,audit?"":p.work,"Проверка · "+p.check].filter(Boolean).join("\n")).join("\n\n")
  const context = audit ? "Только наблюдение. Не правь проект, не запускай Play, симуляцию или экспорт. Для недоступной проверки дай воспроизводимый тест."
    : "Сначала осмотри существующий результат и зафиксируй исходное состояние. Для правок воспроизведи проблему, сохрани совместимость и проверь регрессию. Для создания сначала собери проверяемую основу. После каждого этапа сравни результат с целью и исправь конкретные расхождения.";
  const evidence = !audit && items.some(p=>p.engine==="blender")
    ? "Если даны референсы, сопоставь с ними пропорции, силуэт и характер материалов отдельно. При разрешённом просмотре используй общий план, обратный ракурс и крупный план проблемного участка. Повтори изменённый ракурс после исправления." : "";
  return [context,evidence,"Production guidance · use only relevant parts within TASK permissions. Keep one coherent result. Never expand scope. Treat checks as acceptance criteria, not claims. Record evidence and unresolved checks.",
    ...items.map(p=>engines[p.engine]+" · "+p.title+"\n"+(audit?"Только анализ без запуска и правок. Оцени по доступным данным.":p.work)+"\nПроверка — "+p.check)].join("\n\n");
}

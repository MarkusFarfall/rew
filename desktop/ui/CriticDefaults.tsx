import "./critic-defaults.css";
import { useState } from "react";
import { ScanEye } from "lucide-react";
import { ApiRoute, type ApiState } from "../../src/ApiRoute";
import { ModelSwitch } from "../../src/ModelSwitch";
import { models, type Model } from "../../src/nyx";

const key = "studio.critic.defaults.v1";
type Choice = { discover:boolean; enabled: boolean; references: boolean; budget: number; model?: Model };
function read(): Choice {
  const initial = {discover:true,enabled:true,references:false,budget:100000};
  try {
    const p = JSON.parse(localStorage.getItem(key) || "{}");
    return {
      discover:p.discover!==false, enabled:p.enabled !== false, references:p.references === true,
      budget:Number.isInteger(p.budget) && p.budget>=1000 && p.budget<=10000000 ? p.budget : initial.budget,
      model:Object.hasOwnProperty.call(models,p.model) ? p.model : undefined,
    };
  } catch {return initial}
}

export function useCriticDefaults(api?: ApiState) {
  const [choice,set] = useState(read);
  const [persisted,persist] = useState(true);
  const model = choice.model ?? (api?.routes["claude-haiku-5-5"]?.length ? "claude-haiku-5-5" :
    api?.routes["glm-5.3-flash"]?.length ? "glm-5.3-flash" : "claude-haiku-5-5");
  const available = !!api?.routes[model]?.length;
  const options = {...choice,model,enabled:choice.enabled && available};
  function update(patch:Partial<Choice>) {
    const next={...choice,...patch};
    set(next);
    try {localStorage.setItem(key,JSON.stringify(next));persist(true)}
    catch {persist(false)}
  }
  return {choice,options,available,update,persisted};
}

export function CriticDefaults({choice,options,available,update,persisted}:ReturnType<typeof useCriticDefaults>) {
  const [expanded,expand]=useState(false);
  const price=(choice.budget/1e6).toFixed(choice.budget%10000 ? 3 : 2);
  return <section className="review-defaults" aria-label="Критик новой задачи">
    <div className="rd-row">
      <label><input type="checkbox" checked={choice.enabled} aria-describedby="critic-new-state" onChange={e=>update({enabled:e.target.checked})}/>
        <ScanEye size={16}/>Автокритик</label>
      <button type="button" aria-expanded={expanded} onClick={()=>expand(!expanded)}>
        {expanded?"Свернуть":"Лимит $"+price+" ▾"}
      </button>
    </div>
    <small id="critic-new-state">{options.enabled ? models[options.model].title+(choice.discover ? " · этапы, финал и до 4 кадров из renders при пропуске этапа." : " · этапы и финал.")+" Кадры и контекст уйдут в Nyxos в пределах бюджета."
      : choice.enabled ? "Без ключа критик не запустится. После подключения ключа включится для новых задач." : "Автопроверка выключена для новых задач."}</small>
    {expanded && <>
      <ModelSwitch label="Модель автокритика" value={options.model} onChange={model=>update({model})}/>
      <label className="rd-row">Бюджет на задачу, $
        <input type="number" min="0.001" max="10" step="0.001" defaultValue={price}
          onChange={e=>{
            const value=Math.round(e.target.valueAsNumber*1000)*1000;
            if(value>=1000 && value<=10000000) update({budget:value});
          }}
          onBlur={e=>{
            const value=Math.round(Number(e.target.value.replace(",","."))*1000)*1000;
            if(value>=1000 && value<=10000000) update({budget:value});
            else e.target.value=price;
          }}/>
      </label>
      <label><input type="checkbox" checked={choice.discover} onChange={e=>update({discover:e.target.checked})}/>
        Подхватывать кадры из папки задачи</label>
      <small>Если агент пропустит этап, до 4 свежих кадров из renders этой задачи уйдут в Nyxos в пределах бюджета.</small>
      <label><input type="checkbox" checked={choice.references} onChange={e=>update({references:e.target.checked})}/>
        Разрешить фото агента</label>
      <small>До 6 референсов за этап попадут в Nyxos. Расход может вырасти.</small>
    </>}
    {(expanded || (choice.enabled && !available)) && <ApiRoute model={options.model}/>}
    {!persisted && <small>Выбор сохранится только до закрытия окна.</small>}
  </section>;
}

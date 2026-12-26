import {allowsMultiple, changeMode, toggleModule} from "./presets";
import {recommendations} from "./prompts/routing";
import {newSkills} from "./prompts/newSkills";
import { Reference } from "./Reference";
import { examples } from "./examples";
import { useState } from "react";
import { kitSkills } from "./prompts/kitSkills";
import type { Options } from "./prompts/profiles";
import { available, choices, features, groups, selected, skillsFor } from "./prompts/modules";

type Props = {
  id: string;
  options: Options;
  set: <K extends keyof Options>(key: K, value: Options[K]) => void;
};

const field = "field";

export function Modules({ id, options, set, update }: Props & {update: (next: Options)=>void}) {
  if (!groups[id]) return null;
  const active = selected(id, options);
  const modes = allowsMultiple(id) && id !== "unity-ui" ? undefined : choices[id];
  const choose = (key: string, value: string) => set("choices", { ...options.choices, [key]: value });

  return (
    <section className="options-box">
      {modes && <label >
        {id === "unity-ui" ? "Стиль" : id === "pipeline" ? "Источник модели" : "Режим"}
        <select className={field} value={options.choices[id] ?? modes[0][0]} onChange={e => update(changeMode(id, e.target.value, options))}>
          {modes.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>}
      {id === "pipeline" && <label >Платформа
        <select className={field} value={options.choices.platform ?? ""} onChange={e => choose("platform", e.target.value)}>
          <option value="">По проекту</option>
          {["PC", "Mobile", "WebGL", "VR"].map(name => <option key={name}>{name}</option>)}
        </select>
      </label>}
      {id === "unity-video" && <div className="video-fields">
        <label>Длительность, с
          <input className={field} type="number" min={1} value={options.duration || ""}
            onChange={e => set("duration", Math.max(0, Math.round(Number(e.target.value))))}
            onBlur={() => { if (!options.duration) set("duration", 10); }} />
        </label>
        <label>FPS<select className={field} value={options.fps} onChange={e => set("fps", Number(e.target.value))}>
          {[24, 25, 30, 50, 60, 120].map(fps => <option key={fps}>{fps}</option>)}
        </select></label>
        <label>Размер кадра<select className={field} value={options.resolution} onChange={e => set("resolution", e.target.value)}>
          {["1920×1080", "2560×1440", "3840×2160", "1080×1920", "1080×1080"].map(size => <option key={size}>{size}</option>)}
        </select></label>
      </div>}
      <div className="form-group">
        <span className="form-label">{id === "audit" ? "Что проверить в первую очередь" : "Дополнения к задаче"}</span>
        <div className="chips-wrap">
          {available(id, options).map(key => {
            const disabled = !options.save && (key === "mp4" || key === "png");
            const checked = active.includes(key);
            return (
              <button type="button" key={key} aria-pressed={checked} disabled={disabled}
                className={checked ? "module-chip selected" : "module-chip"}
                onClick={() => update(toggleModule(id,key,options))}>
                <span className="play-badge" aria-hidden>✓</span>{features[key].label}
              </button>
            );
          })}
        </div>
      </div>
      {id === "unity-video" && !options.save && <p>Для записи файлов включи сохранение на диск.</p>}
    </section>
  );
}

export function SkillSummary({id,options}:Pick<Props,"id"|"options">) {
  const reasons = recommendations(id,options,selected(id,options));
  const names = skillsFor(id,options).filter(name=>examples[name]);
  if (!names.length) return null;
  const manual = options.modules["skills:"+id] ?? [];
  const matches = names.filter(name=>reasons.has(name));
  return <details className="skill-summary section-block">
    <summary>Скиллы в промте · {names.length}
      <small>{matches.length ? matches.slice(0,3).map(name=>examples[name][0]).join(" · ") + (matches.length>3 ? " и ещё "+(matches.length-3) : "") : "Посмотреть состав и назначение"}</small>
    </summary>
    <p className="mode-note">Подбор меняется вместе с настройками. Добавить свои можно в разделе «Настройки промта».</p>
    {[...matches,...names.filter(name=>!reasons.has(name))].map(name=>
      <details className="skill-help" key={name}><summary>{examples[name][0]} <span>{reasons.get(name) ?? (manual.includes(name) || options.extraSkills.includes(name) ? "Вручную" : "Профиль и модули")}</span></summary>
        <code>{name}</code><p>{examples[name][1]}</p>
      </details>)}
  </details>;
}

export function SkillPicker({ id, options, set }: Props) {
  const [onlyNew,setOnlyNew]=useState(false);
  const [query, setQuery] = useState("");
  const key = "skills:" + id;
  const manual = options.modules[key] ?? [];
  const active = skillsFor(id, options);
  const matches = kitSkills.filter(name => (!onlyNew || name in newSkills) && [name, ...examples[name]].join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  return (
    <details className="options-box">
      <summary className="form-label">Скиллы MCP · {kitSkills.length} в наборе · {manual.length} добавлено</summary>
      <p className="mcp-sub">Выбор действует для текущего профиля. Базовые инструкции подключаются автоматически.</p>
      {active.length > 0 && <div className="chips-wrap">
        {[...new Set([...active,...manual])].map(name => manual.includes(name) ?
          <button key={name} className="module-chip selected" onClick={() => set("modules", {
            ...options.modules, [key]: manual.filter(skill => skill !== name)
          })}>{name}{!active.includes(name) && " · отключён"} ×</button> : <code key={name} className="module-chip">{name}</code>)}
      </div>}
      <input type="search" className="field" placeholder="Поиск по названию или примеру" aria-label="Поиск скилла" value={query} onChange={e => setQuery(e.target.value)} />
      <button className="example-btn" aria-pressed={onlyNew} onClick={()=>setOnlyNew(!onlyNew)}>{onlyNew ? "Показать все скиллы" : "Только новые · "+Object.keys(newSkills).length}</button>
      <div className="skill-list">
        {matches.map(name => (
          <div className="skill-entry" key={name}>
            <details className="skill-help">
              <summary>{examples[name][0]}<code>{name}</code></summary>
              <p>{examples[name][1]}</p><Reference id={name}/>
            </details>
            <button className="inspect" aria-label={"Добавить " + name} disabled={active.includes(name) || manual.includes(name)}
              onClick={() => set("modules", { ...options.modules, [key]: [...manual, name] })}>
              {active.includes(name) ? "✓" : "+"}
            </button>
          </div>
        ))}
        {!matches.length && <span className="mcp-sub">В архиве такого скилла нет</span>}
      </div>
      <label>Свои скиллы для всех профилей
        <input className="field" value={options.extraSkills} onChange={e => set("extraSkills", e.target.value)} placeholder="Имена через запятую" />
      </label>
    </details>
  );
}

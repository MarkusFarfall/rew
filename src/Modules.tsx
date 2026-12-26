import { Reference } from "./Reference";
import { examples } from "./examples";
import { useState } from "react";
import { kitSkills } from "./prompts/kitSkills";
import type { Options } from "./prompts/profiles";
import { available, choices, features, groups, multiEngine, selected, skillsFor } from "./prompts/modules";

type Props = {
  id: string;
  options: Options;
  set: <K extends keyof Options>(key: K, value: Options[K]) => void;
};

const field = "field";

export function Modules({ id, options, set }: Props) {
  if (!groups[id]) return null;
  const active = selected(id, options);
  const modes = choices[id];
  const choose = (key: string, value: string) => set("choices", { ...options.choices, [key]: value });

  return (
    <section className="options-box">
      {multiEngine.includes(id) && (
        <label >Редактор
          <select className={field} value={options.engine} onChange={e => set("engine", e.target.value as Options["engine"])}>
            <option value="auto">По задаче</option><option value="unity">Unity</option><option value="blender">Blender</option>
          </select>
        </label>
      )}
      {modes && <label >
        {id === "unity-ui" ? "Стиль" : id === "pipeline" ? "Источник модели" : "Режим"}
        <select className={field} value={options.choices[id] ?? modes[0][0]} onChange={e => choose(id, e.target.value)}>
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
            const current = options.modules[id] ?? [];
            return (
              <button type="button" key={key} aria-pressed={checked} disabled={disabled}
                className={checked ? "module-chip selected" : "module-chip"}
                onClick={() => set("modules", { ...options.modules, [id]: checked ? current.filter(k => k !== key) : [...current, key] })}>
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

export function SkillPicker({ id, options, set }: Props) {
  const [query, setQuery] = useState("");
  const key = "skills:" + id;
  const manual = options.modules[key] ?? [];
  const active = skillsFor(id, options);
  const matches = kitSkills.filter(name => [name, ...examples[name]].join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  return (
    <details className="options-box">
      <summary className="form-label">Скиллы MCP · {kitSkills.length} в наборе · {manual.length} добавлено</summary>
      <p className="mcp-sub">Выбор действует для текущего профиля. Базовые инструкции подключаются автоматически.</p>
      {active.length > 0 && <div className="chips-wrap">
        {active.map(name => manual.includes(name) ?
          <button key={name} className="module-chip selected" onClick={() => set("modules", {
            ...options.modules, [key]: manual.filter(skill => skill !== name)
          })}>{name} ×</button> : <code key={name} className="module-chip">{name}</code>)}
      </div>}
      <input type="search" className="field" placeholder="Поиск по названию или примеру" aria-label="Поиск скилла" value={query} onChange={e => setQuery(e.target.value)} />
      <div className="skill-list">
        {matches.map(name => (
          <div className="skill-entry" key={name}>
            <details className="skill-help">
              <summary>{examples[name][0]}<code>{name}</code></summary>
              <p>{examples[name][1]}</p><Reference id={name}/>
            </details>
            <button className="inspect" aria-label={"Добавить " + name} disabled={active.includes(name)}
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

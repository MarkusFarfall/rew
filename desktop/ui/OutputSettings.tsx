import { useState, useEffect } from "react";
import { FolderOpen, Check } from "lucide-react";
import { call } from "./api";

type Mode = "auto" | "studio" | "custom";
type Settings = { mode: Mode; base: string; custom: string; free?: number; error?: string };
const choices: [Mode,string,string][] = [
  ["auto","Автоматически","Правки и связанные файлы рядом с проектом. Отдельные работы в Studio."],
  ["studio","В Studio","Отдельные работы, копии и экспорт в папке Projects внутри Workspace."],
  ["custom","Своя папка","Отдельные работы, копии и экспорт на выбранном диске."],
];

export function OutputSettings({legacy}:{legacy:boolean}) {
  const [prefs,set] = useState<Settings>();
  const [error,fail] = useState("");
  const [busy,wait] = useState(false);
  const [saved,mark] = useState(false);
  async function update(mode?:Mode) {
    wait(true); fail(""); mark(false);
    try {
      const custom = mode==="custom" ? await call<string|null>("pick_output") : undefined;
      if (custom===null) return;
      const next = await call<Settings>(mode ? "output_save" : "output_status",{mode,custom});
      set(next); mark(!!mode);
    } catch(e) {fail(String(e));} finally {wait(false);}
  }
  useEffect(()=>{void update()},[]);
  if (legacy) return <p>Расположение результатов выбирается на компьютере, где запущен внешний мост.</p>;
  return <section className="save-location">
    <h3>Куда сохранять результаты</h3>
    <p>Во всех режимах проект остаётся на своём диске. Звуки, текстуры и модели для него агент сохраняет внутри проекта.</p>
    <div className="save-options">
      {choices.map(([mode,label,help])=><button key={mode} disabled={busy} aria-pressed={mode===prefs?.mode} onClick={()=>update(mode)}>
        <b>{mode===prefs?.mode && <Check/>}{label}</b>
        <span>{help}</span>
      </button>)}
    </div>
    {prefs && <>
      <small>Папка для отдельных работ{prefs.free!=null ? " · свободно "+(prefs.free/1073741824).toFixed(1)+" ГиБ":""}</small>
      <code>{prefs.base}</code>
      <div className="line">
        <button disabled={busy||!!prefs.error} onClick={()=>call("open_projects").catch(e=>fail(String(e)))}><FolderOpen/>Открыть папку</button>
        {prefs.mode==="custom" && <button disabled={busy} onClick={()=>update("custom")}>Изменить папку</button>}
        <button disabled={busy} onClick={()=>update()}>Проверить</button>
        {saved && <span role="status">Сохранено</span>}
      </div>
    </>}
    {(error || prefs?.error) && <p role="alert" className="warn">{error || prefs?.error}</p>}
    <p>Для каждой задачи агент 11.4 создаёт подпапку при подготовке записи. Полный путь виден в «Диалог → Проект». Обменник и временные превью остаются в Workspace. Уже созданные файлы останутся на месте.</p>
  </section>;
}

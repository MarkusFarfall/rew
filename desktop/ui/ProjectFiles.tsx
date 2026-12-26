import { useState, useEffect, useRef } from "react";
import { call } from "./api";

type Result = { matches: string[][]; parent?: string; partial?: boolean; job?: string; error?: string };

export function ProjectFiles({ value,task }: { value: unknown;task?:string }) {
  const serialized = JSON.stringify(value);
  const names: string[] = (Array.isArray(value) ? value : [value]).map(x =>
    typeof x === "string" ? x : x?.path || JSON.stringify(x));
  const [result, set] = useState<Result>();
  const [busy, wait] = useState(false);
  const [note, notify] = useState("");
  const generation = useRef(0);

  async function search(pick = false) {
    const id = ++generation.current;
    wait(true);
    notify("");
    try {
      const parent = pick ? await call<string | null>("pick_search") : null;
      if (pick && !parent) return;
      let r = await call<Result>("project_files", { names, parent,task });
      while (r.job && id === generation.current) {
        await new Promise(resolve => setTimeout(resolve, 400));
        if (id !== generation.current) return;
        r = await call<Result>("project_files", { job: r.job });
      }
      if (id === generation.current) {
        if (r.error) notify(r.error);
        else set(r);
      }
    } catch (e) { if (id === generation.current) notify(String(e)); }
    finally { if (id === generation.current) wait(false); }
  }
  useEffect(() => {
    set(undefined);
    if (names.length) void search();
    return () => { generation.current++; };
  }, [serialized,task]);
  if (!names.length) return <p>Пути ещё не записаны.</p>;
  return <div className="output-paths">
    {names.map((name,i) => {
      const paths = result?.matches?.[i] || [];
      return <div key={i} className="output-file">
        <b>{name.split(/[\\/]/).pop() || name}</b>
        {(!paths.length || result?.parent) && <code>{name}</code>}
        {result && !paths.length && <p>Файл не найден. Выберите папку проекта или диск для поиска.</p>}
        {!!paths.length && result?.parent && <small>Совпадения по имени · проверьте папку</small>}
        {(paths.length ? paths : [name]).map(path => <div key={path}>
          {!!paths.length && <code>{path}</code>}
          <div className="line">
            {!!paths.length && <button onClick={() => call("reveal_output",{path}).catch(e=>notify(String(e)))}>Показать в Проводнике</button>}
            <button onClick={() => call("copy",{text:path,connect:false}).then(()=>notify("Скопировано")).catch(e=>notify(String(e)))}>
              {paths.length ? "Скопировать путь" : "Скопировать запись"}
            </button>
          </div>
        </div>)}
      </div>;
    })}
    {result?.parent && <code>Поиск в {result.parent}</code>}
    {result?.partial && <p>Показана часть результатов. Уточните папку поиска.</p>}
    <button disabled={busy} onClick={()=>search(true)}>{busy ? "Проверяю пути…" : "Найти файлы на компьютере"}</button>
    <button onClick={()=>call("open_projects").catch(e=>notify(String(e)))}>Папка результатов</button>
    <span role="status">{note}</span>
  </div>;
}

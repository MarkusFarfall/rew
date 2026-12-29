import { useState, useEffect, useRef } from "react";
import { call, when } from "./api";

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


type Observed = {
  files: {path:string; bytes:number; modified:number}[];
  render_ids: string[];
  scans?:Record<string,{at:number;stale?:boolean;checked:number;total:number;partial:string[];inspect:[number,string,string,string,number][]}>;
};

export function Recovery({ task, live=false }: {task:string; live?:boolean}) {
  const [data, set] = useState<Observed>();
  const [feedback, say] = useState("");
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    set(undefined);
    say("");
    async function update() {
      try {
        const s = await call("summary", {id:task});
        if (active) set(s?.recovery);
      } catch {
        if (active) say("Журнал файлов временно недоступен");
      } finally {
        if (active && live) timer = setTimeout(update, 24000);
      }
    }
    void update();
    return () => {active=false; clearTimeout(timer)};
  },[task,live]);
  if (!data) return feedback ? <small>{feedback}</small> : null;
  const copy = (text:string) => call("copy",{text,connect:false})
    .then(()=>say("Скопировано")).catch(e=>say(String(e)));
  return <details className="saved-progress">
    <summary>Журнал восстановления · файлов {data.files.length} · заданий Blender {data.render_ids.length}</summary>
    <p>Последние пути из папки задачи и попытки запуска Blender. Записи сохраняются независимо от отчёта агента. Проверьте файлы перед продолжением.</p>
    {Object.entries(data.scans??{}).map(([key,scan])=><div className="output-file" key={key}>
      <b>{key==="unity"?"Unity":"Blender"} · {scan.stale?"Предыдущий замер":"Автопроверка"} · {when(scan.at)}</b>
      <small>Проверок {scan.checked} · сигналов {scan.total}{scan.partial.length?" · частичный охват":""}</small>
      {scan.inspect.slice(0,3).map(([p,k,a,b],i)=><code key={i}>P{p} · {k} · {a}{b?" ↔ "+b:""}</code>)}
    </div>)}
    {!!data.render_ids.length && <div className="line">
      {data.render_ids.map(id=><button key={id} title="Скопировать ID задания" onClick={()=>copy(id)}>{id}</button>)}
    </div>}
    {feedback && <small role="status">{feedback}</small>}
    <div className="output-paths">
      {data.files.map(f=><div key={f.path} className="output-file">
        <b>{f.path.includes("StudioRecovery")?"Страховочная копия · ":""}{f.path.split(/[\\/]/).pop()}</b>
        <small>{when(f.modified)} · {f.bytes<1024 ? f.bytes+" Б" : f.bytes<1024**2 ? Math.ceil(f.bytes/1024)+" КБ" : (f.bytes/1024**2).toLocaleString("ru",{maximumFractionDigits:2})+" МБ"}</small>
        <code>{f.path}</code>
        <div className="line">
          <button onClick={()=>call("reveal_output",{path:f.path}).catch(e=>say(String(e)))}>Показать в Проводнике</button>
          <button onClick={()=>copy(f.path)}>Скопировать путь</button>
        </div>
      </div>)}
    </div>
  </details>
}

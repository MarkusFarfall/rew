import {catalogVersion} from "./webPlan";
import {library} from "./library";
import {QualityMemory} from "./QualityMemory";
import {FirstPass} from "./nyx";
import { ApiRoute, useRoute } from "./ApiRoute";
import { ModelSwitch } from "./ModelSwitch";
import { useEffect, useState, useRef } from "react";
import {
  PlannerError,
  sensitive,
  analyze,
  estimate,
  groupFor,
  Model,
} from "./nyx";
import { verifyAssemblyPlan, type Spec } from "./tasks";
type Choice = Model | "local";
type Result = Awaited<ReturnType<typeof analyze>> & { signature: string };
export function usePlanner(
  spec: Spec,
  vault?: (action: string, fields?: object) => Promise<string>,
  projectId?: string,
  localRevision?:string,
) {
  const [first,rememberFirst]=useState<{signature:string,pass:FirstPass}>();
  const [choice, choose] = useState<Choice>("local"),
    [key, update] = useState(""),
    [notice, tell] = useState(""),
    [busy, setBusy] = useState(false),
    [result, save] = useState<Result>(),
    [error, fail] = useState("");
  const [diagnostic, details] = useState("");
  const [contextNote,showContextNote]=useState("");
  const [context, describe] = useState(""),
    [reading, read] = useState(false);
  const hasRoute = useRoute(choice);
  const [origin, remember] = useState("");
  const sourceKey = JSON.stringify(spec.source) || "";
  const visible = sourceKey === origin ? context : "";
  const changeContext = (v: string) => {
    showContextNote("");
    remember(sourceKey);
    describe(v.slice(0, 4000));
  };
  function appendContext(v:string){
    if(visible.includes(v))return;
    const next=[visible,v].filter(Boolean).join("\n");
    if(next.length>4000){showContextNote("Контекст больше 4000 символов. Сократите его и добавьте сводку снова.");return}
    changeContext(next);
    showContextNote("Контекст добавлен. Проверьте его в настройках модели перед отправкой.");
  }
  async function snapshot() {
    if (!vault) return;
    read(true);
    details("");
    fail("");
    try {
      const data: any = await vault("snapshot", {
        editors:
          spec.engine.startsWith("babylon") ? spec.engine.split("-") : spec.engine === "unity" || spec.engine === "blender"
            ? [spec.engine]
            : ["unity", "blender"],
      });
      if (spec.source) {
        const prev: any = await vault("load", spec.source);
        data.previous = {
          verified: prev.data.verified,
          next: prev.data.next,
          issues: prev.data.issues,
        };
      }
      appendContext(JSON.stringify(data, null, 2));
    } catch {
      fail("Проверьте мост и доступность исходной работы.");
    } finally {
      read(false);
    }
  }
  const controller = useRef<AbortController | null>(null);
  const signature = JSON.stringify([
    projectId,
    spec.task,
    spec.guides,
    spec.manualGuides,
    spec.webProject, localRevision, spec.pinned, spec.excluded, catalogVersion, spec.refs,
    spec.engine,
    spec.mode,
    spec.quality,
    spec.freedom,
    spec.save,
    spec.web,
    spec.paid,
    spec.source, spec.history, spec.backup,
    visible,
    sourceKey,
    choice,
  ]);
  const pass=first?.signature===signature?first.pass:undefined;
  const current = result?.signature === signature ? result : undefined;
  useEffect(() => {
    details("");
    fail("");
    return () => controller.current?.abort();
  }, [signature]);
  async function run() {
    if (choice === "local" || busy || current) return;
    const c = new AbortController();
    controller.current = c;
    let timeout = setTimeout(() => c.abort("timeout"), 130000);
    setBusy(true);
    details("");
    fail("");
    try {
      const studio = vault ? async (body:object) => {
        const job:any=await vault("nyx_api",{op:"plan",body});
        while(!c.signal.aborted){
          await new Promise(r=>setTimeout(r,450));
          const result:any=await vault("nyx_api",{op:"poll",ticket:job.ticket});
          if(result.busy)continue;
          if(result.error)throw Error(result.error);
          return result.data;
        }
        throw Error("Ожидание остановлено. Списание возможно.");
      } : undefined;
      const data=await analyze(spec,choice,key.trim(),c.signal,visible,studio,stage=>{
        clearTimeout(timeout);timeout=setTimeout(()=>c.abort("timeout"),235000);
        if(!c.signal.aborted)rememberFirst({signature,pass:stage});
      },pass,!!projectId);
      if(!c.signal.aborted) {
        if(vault)verifyAssemblyPlan(spec,data.hints,data.notes,visible);
        save({...data,signature});
      }
    } catch (e) {
      if(!(e instanceof Error))e=Error(String(e));
      if (!c.signal.aborted && e instanceof PlannerError) details(e.raw);
      if (!c.signal.aborted || c.signal.reason === "timeout")
        fail(e instanceof Error ? e.message : "Ошибка подбора.");
    } finally {
      clearTimeout(timeout);
      setBusy(false);
    }
  }
  const panel = (copyAction?:React.ReactNode) => (
    <div className="nt-card nyx">
      {contextNote&&<p role="status">{contextNote}</p>}
      {vault&&projectId&&<QualityMemory vault={vault} id={projectId} add={v=>appendContext(v)}/>}
      <div className="nt-row">
        <b>Планировщик</b>
        <ModelSwitch label="Модель планировщика" local value={choice} onChange={choose} disabled={busy} />
      </div>
      {choice !== "local" && (
        <>
          {(!current||!vault)&&<p>
            Два платных запроса к Nyxos. Сначала отправим задачу, настройки, контекст, названия материалов и примеры заданий. Затем отправим задачу с контекстом и выбранными инструкциями. Уберите секреты.{vault&&!projectId?" Из вложений передаётся только их количество.":""}
          </p>}
          <details className="nt-context">
            <summary>{visible?"Контекст добавлен · "+visible.length+" симв.":"Добавить контекст проекта"}</summary>
            <div className="nt-plan">
            {vault&&!projectId&&<QualityMemory vault={vault} add={v=>appendContext(v)}/>}
            {vault && (
              <button disabled={busy || reading} onClick={snapshot}>
                {reading
                  ? "Читаю сцену…"
                  : "Получить контекст редактора" +
                    (spec.source ? " и прошлой работы" : "")}
              </button>
            )}
            <label>
              Контекст проекта · необязательно
              <textarea
                maxLength={4000}
                rows={visible ? 5 : 1}
                value={visible}
                placeholder="Версии, открытая сцена, особенности проекта…"
                onChange={(e) => changeContext(e.target.value)}
              />
            </label>
            {visible && (
              <>
                <p>
                  Этот текст уйдёт в Nyxos вместе с заданием. Проверьте имена и
                  удалите лишнее.
                </p>
                <button onClick={() => changeContext("")}>
                  Очистить контекст
                </button>
              </>
            )}
            </div>
          </details>
          {vault?<ApiRoute model={choice}/>:<div className="nyx-key">
            <input
              type="password"
              autoComplete="off"
              aria-label="API-ключ Nyxos"
              placeholder="Личный API-ключ Nyxos"
              maxLength={512}
              value={key}
              disabled={busy}
              onChange={(e) => {
                rememberFirst(undefined); save(undefined); update(e.target.value);
                tell("");
                details("");
                fail("");
              }}
            />
            {!!key && <button disabled={busy} onClick={()=>update("")}>Очистить</button>}
          </div>}
          {!vault&&<p role="status">{notice || "Нужен ключ AUTO-" + groupFor(choice).toUpperCase() + ". Хранится только в памяти окна."}</p>}
          <div className="nyx-key">
            {current && copyAction ? copyAction : <button
              className="nyx-run"
              onClick={run}
              disabled={
                reading || busy || (vault?!hasRoute:!key.trim()) || !spec.task || !!current
              }
            >
              {busy
                ? pass?"2/2 · Прорабатываю…":"1/2 · Отбираю…"
                : current
                  ? "Подбор завершён"
                  : pass?"Повторить только проработку":error?"Повторить подбор":"Подобрать через ИИ"}
            </button>}
            <small>
              {current
                ? current.bill == null
                  ? "Nyxos не сообщил расход токенов"
                  : "По токенам ≈ $" + current.bill.toFixed(6)
                : pass?"Отбор готов. Повтор оплачивается отдельно.": "Два этапа ≈ $" +
                  estimate(spec, choice, visible).toFixed(6)}
            </small>
          </div>
          {pass&&!current&&<p role="status">Отбор · {pass.selected.skills.length} навыков · {pass.selected.ids.length} шаблонов {pass.bill!=null?" · ≈ $"+pass.bill.toFixed(6):""}</p>}
          {[...new Set(current?.notes)].map((note) => (
            <p key={note} role="status">
              {note}
            </p>
          ))}
          {((!vault&&current?.raw) || diagnostic) && (
            <details>
              <summary>Посмотреть ответ модели</summary>
              <pre
                style={{
                  whiteSpace: "pre-wrap",
                  overflowWrap: "anywhere",
                  maxHeight: 280,
                  overflow: "auto",
                }}
              >
                {current?.raw || diagnostic}
              </pre>
            </details>
          )}
          {error && (
            <p role="alert">
              {error} Можно выбрать бесплатный локальный режим.
            </p>
          )}
          {pass&&(!current||!vault)&&pass.selected.ids.length>0&&<details className="nt-result"><summary>Исходные шаблоны · {pass.selected.ids.length}</summary>
            {pass.selected.ids.map((id,i)=>{
              const g=library.find(item=>item.id===id);
              return g&&<div className="nt-plan" key={id}><b>{i?"Дополнительный":"Основной"} · {g.title}</b>
                {pass.selected.mode!=="audit"&&<p>{g.work}</p>}<p>Проверка — {g.check}</p></div>
            })}
          </details>}
          {current?.hints.title && !projectId && <p>Название работы · <b>{current.hints.title}</b></p>}
          {current && (
            <details className="nt-result">
              <summary>Проверить и изменить план</summary>
              {vault&&current.raw&&<details><summary>Исходный ответ модели</summary>
                <pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere",maxHeight:280,overflow:"auto"}}>{current.raw}</pre>
              </details>}
              <div className="nt-plan">
              <strong>
                {current.hints.skills.length
                  ? "✓ Навыков выбрано · " + current.hints.skills.length
                  : "✓ План сохранён"}
              </strong>
              <p>{current.hints.skills.join(" · ")}</p>
              {current.hints.production && (["text","checks"] as const).map(field=>
                <label key={field}>
                  {field==="text"?"Техническое задание для агента · EN":"Критерии приёмки · EN"}
                  <textarea rows={field==="text"?8:4}
                    value={current.hints.production![field]}
                    onChange={e=>{
                      const value=e.target.value;
                      if(sensitive(value)||(key.trim().length>=12 && value.includes(key.trim())))return;
                      save({...current,hints:{...current.hints,production:{...current.hints.production!,[field]:value}}});
                    }}/>
                </label>)}
              {current.hints.plan &&
                (
                  [
                    "goal",
                    "priority",
                    "steps",
                    "checks",
                    "reason",
                    "scope",
                    "conflicts",
                    "strategy",
                  ] as const
                ).map((field, i) => (
                  <label key={field}>
                    {
                      [
                        "Результат",
                        "Первый этап",
                        "Порядок работы",
                        "Как проверить",
                        "Почему эти навыки",
                        "Сложность и объём",
                        "Противоречия и решения",
                        "Стратегия выполнения",
                      ][i]
                    }
                    <textarea
                      rows={2}
                      maxLength={600}
                      value={current.hints.plan![field]}
                      onChange={(e) => {
                        const value = e.target.value;
                        if (
                          sensitive(value) ||
                          (key.trim().length >= 12 &&
                            value.includes(key.trim()))
                        )
                          return;
                        save({
                          ...current,
                          hints: {
                            ...current.hints,
                            plan: { ...current.hints.plan!, [field]: value },
                          },
                        });
                      }}
                    />
                  </label>
                ))}
              </div>
            </details>
          )}
        </>
      )}
    </div>
  );
  return {
    panel,appendContext,
    busy, local:()=>choose("local"),
    selected:current?.selected,
    hints: current?.hints,
    pending: choice !== "local" && !current,
    containsKey: key.trim().length >= 12 && spec.task.includes(key.trim()),
  };
}

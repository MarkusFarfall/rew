import { priority, TechnicalReview, needsReview, type Technical } from "./Technical";
import "./critic.css";
import { useRoute } from "../../src/ApiRoute";
import type { CriticTarget } from "./CriticDefaults";
import { models, type Model } from "../../src/nyx";
import { useEffect, useRef, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Check,
  Plus,
  Settings2,
  CircleCheck,
  CircleAlert,
  ScanEye,
  Images,
  Send,
  Undo2,
  X,
  MessageSquarePlus,
  LoaderCircle,
} from "lucide-react";
import { call } from "./api";
import { Attachments } from "./Attachments";
import { Resume } from "./Resume";

type Pref = {
  model: Model;
  mode: string;
  level: string;
  role: string;
  budget: number;
  auto_send: boolean;
  cadence?: string;
  compare?: boolean;
  discover?:boolean;
  agent_refs?:boolean;
  retry_paid?: boolean;
};
type Frame = {
  name: string;
  role: string;
  excluded: boolean;
  new: boolean;
  phase?: string;
  selected: boolean;
  stamp: string;
  remarks: number[];
};
type Issue = {
  proof?: string;
  severity?: string;
  phase?: string;
  stale?: boolean;
  prior_scope?: boolean;
  id: number;
  state: string;
  text: string;
  check: string;
  frame: string;
  released: boolean;
  delivered: boolean;
  fails: number;
  objection?:string;
};
type Review = {
  id: number;
  stage: string;
  rev?:number;
  created: number;
  state: string;
  summary: string;
  note: string;
  answer: string;
  frames: number;
  model?: Model;
  elapsedMs?: number;
  names: string[];
  retryNames?: string[];
  retryCalls?: number;
  views?:Record<string,string>;
  ideas?:string[];
  cost: number;
};
type Focus = {profile:string;rule:string;note:string;workflow?:string};
const browserFailure:Record<string,string>={covered:"перекрыт элемент",overflow:"выход за ширину страницы",exception:"исключение JavaScript",console:"ошибка консоли",step:"проверка действия не прошла",blocked:"запрос заблокирован",http:"ошибка HTTP",mime:"неверный тип ресурса",transport:"сбой загрузки",dialog:"модальное окно"}
type Data = {
  browser?:{job:string;viewport:number[];ok:boolean;crop:boolean;steps:string[];failures:{kind:string;step:number}[]}[];
  linked?:boolean;
  projectOff?:boolean;
  resumeMode?:"off"|"manual"|"auto"|null;
  focus?: Focus;
  technical?:Technical;
  quality?:{id:string;state:string;target:string;evidence:string}[];
  agentOriginals?:string[];
  evidence?: {features?:string[];tests?:string[]};
  prefs: Pref;
  coverage?:{unmatched?:number;rev:number;stage:string;focus?:string;expected:number;submitted:number;matching:number;described:number;missing:number};
  spent: number;
  selected: number;
  references: number;
  status: { busy: boolean; text: string; error: string; new: number };
  idle: number | null;
  active: boolean;
  frames: Frame[];
  remarks: Issue[];
  history: Review[];
};
const labels: Record<string, string> = {
  pending: "В очереди",
  running: "Проверка",
  pass: "Дефектов не видно",
  fix: "Есть замечания",
  unknown: "Нет вердикта",
  skip: "Пропущено",
  error: "Ошибка",
  disputed: "Нужно решение",
  open: "Открыто",
  dismissed: "Снято",
  fixed: "Исправлено",
};
const money = (n: number) => "$" + (n / 1e6).toFixed(6).replace(/0{1,4}$/, "");
const leaf = (n: string) => n.split("/").pop()!;
function Picture({ frame, large = false }: { frame: Frame; large?: boolean }) {
  const ref = useRef<HTMLSpanElement>(null);
  const [src, set] = useState("");
  useEffect(() => {
    let live = true;
    set("");
    const load = () => {
      const parts = frame.name.split("/");
      call("preview", {
        group: parts.slice(0,-1).join("/"),
        name: leaf(frame.name),
        card: !large,
      })
        .then((x) => live && set(x.image || "-"))
        .catch(() => live && set("-"));
    };
    if (large) {
      load();
      return () => {
        live = false;
      };
    }
    const io = new IntersectionObserver(([e]) => {
      if (e.isIntersecting) {
        io.disconnect();
        load();
      }
    });
    io.observe(ref.current!);
    return () => {
      live = false;
      io.disconnect();
    };
  }, [frame.name, frame.stamp, large]);
  return (
    <span ref={ref} className="cr-pic">
      {src === "-" ? (
        "Нет превью"
      ) : src ? (
        <img src={src} alt={leaf(frame.name)} />
      ) : (
        <Images />
      )}
    </span>
  );
}
function Viewer({
  rows,
  index,
  close,
  select,
}: {
  rows: Frame[];
  index: number;
  close: () => void;
  select: (f: Frame) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  const go = (delta: number) =>
    select(rows[(index + delta + rows.length) % rows.length]);
  return (
    <dialog
      className="cr-view"
      ref={dialog}
      onCancel={close}
      onClick={(e) => {
        if (e.target === dialog.current) close();
      }}
      onKeyDown={(e) => {
        if (e.key === "ArrowLeft") go(-1);
        if (e.key === "ArrowRight") go(1);
      }}
    >
      <div>
        <header>
          <span>
            {index + 1} / {rows.length}
          </span>
          <b>{rows[index].name}</b>
          <button aria-label="Закрыть кадр" onClick={close}>
            <X />
          </button>
        </header>
        <main>
          <button
            aria-label="Предыдущий кадр"
            disabled={rows.length < 2}
            onClick={() => go(-1)}
          >
            <ChevronLeft />
          </button>
          <Picture frame={rows[index]} large />
          <button
            aria-label="Следующий кадр"
            disabled={rows.length < 2}
            onClick={() => go(1)}
          >
            <ChevronRight />
          </button>
        </main>
      </div>
    </dialog>
  );
}

function ReviewFocus({focus,evidence}:{focus:Focus;evidence:Data["evidence"]}){
  return <div className="cr-coverage cr-priorities">
    <b>{focus.profile}</b>
    <p>{focus.rule}</p>
    {focus.workflow && <p>{focus.workflow}</p>}
    {focus.note && <p>Ваши критерии · {focus.note}</p>}
    {([["features","Карта деталей"],["tests","Проверки агента"]] as const).map(([k,title])=>
      evidence?.[k]?.length?<div key={k}><b>{title}</b><ul>{evidence[k]?.map((v,i)=><li key={i}>{v}</li>)}</ul></div>:null)}
  </div>
}

export function Critic({
  settings,
  id,
  draft,
  connected,
}: {
  id: string;
  settings:(data:Omit<CriticTarget,"title">)=>void;
  draft: (s: string) => void;
  connected: boolean;
}) {
  const [state, set] = useState<Data>(),
    [error, say] = useState(""),
    [offline, down] = useState(false),
    [busy, wait] = useState(false),
    [materials, showMaterials] = useState(false),
    [role, scope] = useState("result"),
    [zoom, view] = useState<Frame>(),
    [expanded, expand] = useState(false),
    [drops, drop] = useState<string[]>([]);
  const hasKey=useRoute(state?.prefs?.model || "claude-haiku-5-5");
  const ticket = useRef(0),
    working = useRef(false);
  useEffect(() => {
    let live = true,
      reading = false;
    async function read() {
      if (working.current || reading || document.hidden) return;
      reading = true;
      const n = ticket.current;
      try {
        const d = await call<Data>("critic", { id });
        if (live && n === ticket.current) {
          set(d);
          down(false);
        }
      } catch {
        if (live) down(true);
      } finally {
        reading = false;
      }
    }
    void read();
    const timer = setInterval(read, 3000);
    const off = window.__TAURI__?.event?.listen(
      "tauri://drag-drop",
      ({ payload }) => {
        if (
          live &&
          !working.current &&
          !document.querySelector("dialog[open]") &&
          payload.paths?.length
        )
          {drop(payload.paths);showMaterials(true)}
      },
    );
    return () => {
      live = false;
      clearInterval(timer);
      ticket.current++;
      void off?.then((fn) => fn());
    };
  }, [id]);
  async function act(q: object, paths?: string[]) {
    if (working.current) return;
    working.current = true;
    wait(true);
    say("");
    const n = ++ticket.current;
    try {
      if (paths) {
        if (!paths.every((s) => /\.(png|jpe?g|webp)$/i.test(s)))
          throw Error("Выберите только PNG, JPEG или WebP.");
        const add = await call("import", {
          group: role === "result" ? "renders" : "references",
          paths,
          unique: true,
          sync: true,
        });
        q = { ...q, add };
        drop([]);
      }
      const d = await call<Data>("critic", { id, ...q });
      if (n === ticket.current) {
        set(d);
        down(false);
      }
    } catch (e) {
      say(String(e));
    } finally {
      working.current = false;
      wait(false);
    }
  }
  if (!state)
    return (
      <p>
        {offline
          ? "Не удалось открыть журнал. Повторяем подключение…"
          : "Открываю журнал…"}
      </p>
    );
  const { prefs: p, status, remarks, history } = state;
  const off = p.mode === "off",
    ref = role === "reference",
    count = ref ? state.references : state.selected;
  const stageCount=Math.min(24,state.coverage?.matching || 0);
  const narrow=!!stageCount && stageCount<state.selected;
  const rows = state.frames.filter((f) => f.role === role).reverse();
  const index = rows.findIndex((f) => f.name === zoom?.name);
  const pending = remarks.filter((r) => ["open", "disputed"].includes(r.state)).sort((a,b)=>priority(a.severity)-priority(b.severity)),
    resolved = remarks.filter((r) => !pending.includes(r));
  const latest = history.find((h) => !["pending", "running"].includes(h.state));
  const remaining=latest?.retryNames ?? latest?.names ?? [];
  const canRetry = latest?.state === "error" && latest.frames > 0 && remaining.length>0 &&
    remaining.every(name => state.frames.some(f => f.role === "result" && f.name === name && f.selected && f.phase!=="stale"));
  const idle = state.idle;
  const exhausted = state.spent >= p.budget;
  function issue(r: Issue) {
    const f = state!.frames.find(
      (f) => f.role === "result" && f.name === r.frame,
    );
    const proof = r.proof && state!.frames.find(frame => frame.role==="result" && frame.name===r.proof && frame.phase!=="stale");
    const open = r.state === "open";
    const update = (doAction: string) => act({ remark: r.id, do: doAction });
    return (
      <article key={r.id} className="cr-issue" data-state={r.state}>
        {f && (
          <button
            className="cr-shot"
            title={f.name}
            onClick={() => {
              scope("result");
              view(f);
            }}
          >
            <Picture frame={f} />
          </button>
        )}
        <div>
          <div className="cr-meta">
            <strong>
              #{r.id} · {labels[r.state]}
              {" · "}{({critical:"Критично",major:"Важно",minor:"Деталь",suggestion:"Идея"} as Record<string,string>)[r.severity || "major"]}
            </strong>
            {open && (
              <span>
                {r.phase==="corrected" ? "Агент исправил · ждёт проверки" : r.phase==="verify" ? "Ждёт проверки" : r.phase==="doing" ? "В работе" : r.delivered
                  ? "Передано агенту"
                  : r.released
                    ? "При следующем вызове агента"
                    : "Только в Studio"}
              </span>
            )}
            {r.fails > 0 && <span>Без изменений · {r.fails}</span>}
          </div>
          {open && r.prior_scope && <small>После проверки пришло уточнение. Если замечание уже не относится к работе, его можно снять.</small>}
          {open && r.stale && <small>Исходный кадр изменился или исключён. Нужна свежая проверка.</small>}
          <p>{r.text}</p>
          {proof ? <button onClick={()=>{scope("result");view(proof)}}>Открыть проверочный кадр</button>
            : r.proof && <small>Проверочный кадр недоступен</small>}
          {r.objection && <p className="cr-objection"><b>Возражение агента</b> · {r.objection}</p>}
          {r.check && <small>Как проверить — {r.check}</small>}
          <div className="cr-actions">
            {open && !r.released && (
              <button disabled={busy || off} onClick={() => update("release")}>
                <Send />
                Передать агенту
              </button>
            )}
            {(open || r.state === "disputed") && (
              <>
                <button disabled={busy} onClick={() => update("dismiss")}>
                  {r.prior_scope ? "Уже не актуально" : "Не дефект"}
                </button>
                {state?.active && (
                  <button
                    onClick={() =>
                      draft(
                        [r.frame, r.text, r.check].filter(Boolean).join(" · "),
                      )
                    }
                  >
                    <MessageSquarePlus />В черновик
                  </button>
                )}
              </>
            )}
            {!open && (
              <button disabled={busy} onClick={() => update("reopen")}>
                <Undo2 />
                Вернуть
              </button>
            )}
          </div>
        </div>
      </article>
    );
  }
  const staleScan=Object.values(state.technical||{}).some(v=>v.stale);
  const webFailure=state.browser?.some(x=>!x.ok)
  const urgent=webFailure||Object.values(state.technical||{}).some(v=>!v.stale&&needsReview(v));
  const failed=!status.busy&&latest?.state==="error";
  const blocked=offline||!hasKey||exhausted||off;
  const headline=offline?"Нет связи со Studio":state.projectOff?"Агент проверяет работу самостоятельно":status.busy?status.text:off?"Визуальный критик выключен":
    !hasKey?"Нужен ключ API":exhausted?"Лимит проверки исчерпан":failed?status.text:
    webFailure?"Не все проверки в браузере прошли":urgent?"Нужно сверить результаты проверки":pending.some(r=>r.state==="disputed")?"Агент оспорил замечание":pending.length?"Есть замечания":
    staleScan?"Нужен свежий замер":p.mode==="manual"?"Ручная проверка":status.text;
  const openSettings=()=>settings({id,focus:state.focus,linked:!!state.linked,mode:p.mode,budget:p.budget,model:p.model});
  const checked=latest?.state==="pass"&&!urgent&&!staleScan&&!pending.length&&!status.new;
  const Icon=off?ScanEye:status.busy?LoaderCircle:failed||urgent||pending.length?CircleAlert:checked?CircleCheck:ScanEye;
  const showDetails=!!(state.focus||state.quality?.length||state.coverage);
  return (
    <div className="cr">
      <section className="cr-head">
        <div className="cr-state" data-failed={!off&&failed} data-alert={urgent||!off&&(!!pending.length||blocked)}>
          <Icon className={status.busy?"cr-spin":""}/>
          <div role="status"><b>{headline}</b>
            <small>{state.projectOff?"Критик отключён в этом проекте · локальные замеры включены":off?"Локальные замеры работают":(p.mode==="auto"?"Авто":"Вручную")+" · "+(models[p.model]?.title||"Nyxos")+" · "+money(state.spent)+" из "+money(p.budget)}</small>
            {!off && p.budget>0 && <progress aria-label="Расход лимита критика" max={p.budget} value={Math.min(state.spent,p.budget)} />}
          </div>
          <button disabled={busy} title="Настройки критика" aria-label="Настройки критика" onClick={openSettings}><Settings2/></button>
        </div>
        <div className="cr-line">
          <button disabled={busy||offline||!!state.projectOff&&status.busy}
            onClick={()=>act({projectOff:!state.projectOff})}>
            {state.projectOff?(state.resumeMode==="auto"?"Вернуть автопроверку":state.resumeMode==="manual"?"Вернуть ручной режим":"Снять отключение в проекте")
              :off?"Оставить выключенным в проекте":"Отключить в этом проекте"}
          </button>
          <small>{status.busy?"Уже отправленный запрос может быть оплачен."
            :state.projectOff?(state.resumeMode==="off"?"В общих настройках проверка тоже выключена.":state.resumeMode==="auto"?"После включения возможны платные проверки.":"Проверку можно будет запускать вручную.")
            :"Другие проекты сохранят свои настройки."}</small>
        </div>
        {!!state.browser?.length&&<details className="cr-coverage" open={!!webFailure}>
          <summary>Edge · последняя отметка · {state.browser.filter(x=>x.ok).length} из {state.browser.length} без ошибок</summary>
          {state.browser.map(x=><p key={x.job} style={{overflowWrap:"anywhere"}}><b>{x.viewport.join(" × ")}{x.crop?" · фрагмент":""}</b> · {x.job} · {x.steps.length?"действий / проверок "+x.steps.length:"открытие страницы"}
            {x.failures.map((f,i)=><small key={i}>{f.step?"Шаг "+f.step+" · ":""}{browserFailure[f.kind]||f.kind}</small>)}</p>)}
          <small>Критик оценивает видимое на снимке. Статус Edge относится только к выполненным шагам.</small>
        </details>}
        {!off&&!blocked&&!status.busy&&!history.length&&!pending.length&&<p className="cr-hint">
          {p.mode==="manual"?"Добавьте кадры и запустите проверку в материалах.":p.cadence==="economy"?"Studio проверит кадры при завершении задачи.":
          "Проверка начнётся автоматически, когда агент передаст кадры."}</p>}
        {!off&&!status.busy&&(!hasKey||exhausted)&&<button className="cr-link" onClick={openSettings}>
          {!hasKey?"Настроить подключение":"Изменить лимит"}</button>}
        {(error||offline||(!off&&status.error))&&<p role="alert">
          {error||(offline?"Подключаемся снова…":status.error)}</p>}
        {!off&&!blocked&&failed&&!canRetry&&<p className="cr-hint">Для повтора нужны те же выбранные кадры. Проверьте выбор в разделе «Кадры и референсы».</p>}
        {!off&&!status.busy&&canRetry&&latest&&<button className="cr-link" disabled={busy||blocked}
          onClick={()=>act({check:true,retry:latest.id})}>
          Повторить оставшиеся · {remaining.length} · платно{(latest.retryCalls??0)>1 && ' · запросов '+latest.retryCalls}
        </button>}
        {latest?.summary&&<p className="cr-verdict">{(status.busy||!!status.new)&&<small>Прошлая проверка · </small>}{latest.summary}</p>}
      </section>
      <TechnicalReview scans={state.technical} compact/>
      <section className="cr-list">
        {!!pending.length && <h3>
          {off?"Прежние замечания":"Замечания"} <span>{pending.length}</span>
        </h3>}
        {!off&&pending.some(r=>r.released && !r.delivered) && (
          <p className="cr-summary">Агент ещё не получил все замечания. Он заберёт их при следующем обращении. Если чат завершился, продолжите задачу в новом чате.</p>
        )}

        {!!latest?.ideas?.length && <details className="cr-coverage cr-priorities">
          <summary>По желанию · {latest.ideas.length}</summary>
          <small>Эти советы не требуют исправления и не отправлены агенту как задачи.</small>
          <ul>{latest.ideas.map((text,i)=><li key={i}>{text}</li>)}</ul>
        </details>}
        {pending.map(issue)}
        {state.active && pending.length > 0 && idle !== null && idle >= 600 && (
          <div className="cr-resume">
            Больше 10 минут без активности. Если чат остановился, продолжите с
            последней отметки.
            <Resume id={id} ready={connected} />
          </div>
        )}
        {!!resolved.length && (
          <details>
            <summary>Исправлено и снято · {resolved.length}</summary>
            {resolved.map(issue)}
          </details>
        )}
      </section>
      <details className="cr-fold" open={materials} onToggle={e=>showMaterials(e.currentTarget.open)}>
        <summary>Кадры и референсы <span>Кадров {state.selected} · образцов {state.references}</span></summary>
        {!off&&!state.references&&!state.agentOriginals?.length&&!state.browser?.length&&state.focus&&<small>Оригинала нет. Добавьте референс для проверки сходства.</small>}
        {!!state.agentOriginals?.length&&<details><summary>Референсы агента · {state.agentOriginals.length}</summary>
          <ul>{state.agentOriginals.map(n=><li key={n}>{n}</li>)}</ul></details>}
      <section className="cr-board">
        <header className="cr-line">
          {[
            ["result", "Кадры", state.selected],
            ["reference", "Референсы", state.references],
          ].map(([k, n, c]) => (
            <button
              key={k}
              aria-pressed={role === k}
              onClick={() => {
                scope(String(k));
                expand(false);
              }}
            >
              {n} · {c}
            </button>
          ))}
          <Attachments
            active={false}
            imagesOnly
            value={[]}
            commit={(add) => {
              if (add.length) void act({ role, add });
            }}
            renderTrigger={(open) => (
              <button
                disabled={busy}
                title={ref ? "Добавить референсы" : "Добавить кадры"}
                onClick={open}
              >
                <Plus />
                Добавить
              </button>
            )}
          />
        </header>
        {!off && <div className="cr-line">
          <button
            title="Платная проверка в Nyxos"
            disabled={
              off ||
              busy ||
              status.busy ||
              !state.selected ||
              !hasKey ||
              exhausted ||
              offline
            }
            onClick={() => act(narrow ? {check:true,current:true,stageRev:state.coverage?.rev} : {check:true})}
          >
            <ScanEye />
            {status.busy ? "Проверяю…" : narrow ? "Проверить этап · "+stageCount : "Проверить выбор · " + state.selected + (state.selected>8 ? " · групп " + Math.ceil(state.selected/8) : "")} · платно
          </button>
        </div>}
        {narrow && !off && <div className="cr-line">
          <small>По умолчанию проверяем {stageCount} кадров текущего этапа. В общем выборе могут быть старые версии.</small>
          <button disabled={busy||status.busy||offline||!hasKey||exhausted}
            onClick={()=>act({check:true})}>Весь выбор · {state.selected} · платно</button>
        </div>}
        {!!drops.length && (
          <div className="cr-line">
            Добавить в {ref ? "референсы" : "кадры"} · {drops.length}
            <button disabled={busy} onClick={() => act({ role }, drops)}>
              Добавить
            </button>
            <button onClick={() => drop([])}>Отмена</button>
          </div>
        )}
        {!rows.length ? (
          <div className="cr-empty">
            <Images />
            <b>
              {ref
                ? "Добавьте образец для сравнения"
                : "Здесь появятся превью агента"}
            </b>
            <small>
              Перетащите PNG, JPEG или WebP либо выберите их через «Добавить».
            </small>
          </div>
        ) : (
          <>
            <div className="cr-grid">
              {rows.slice(0, expanded ? undefined : 8).map((f) => (
                <div className="cr-tile" data-dim={!f.selected} key={f.name}>
                  <button title={f.name} onClick={() => view(f)}>
                    <Picture frame={f} />
                    <span>{leaf(f.name)}</span>
                    {!ref && <small className="cr-phase" data-phase={f.phase}>
                      {({stale:"Кадр изменён",running:"На проверке",error:"Сбой проверки",skip:"Пропущен",unknown:"Нет вывода",pass:"Проверен",fix:"Проверен"} as Record<string,string>)[f.phase || ""] || (f.new?"Новый":"Без проверки")}
                    </small>}
                  </button>
                  <button
                    disabled={busy || status.busy}
                    className="cr-toggle"
                    aria-pressed={!f.excluded}
                    aria-label={
                      (f.excluded ? "Включить " : "Исключить ") + f.name
                    }
                    onClick={() =>
                      act({ exclude: f.name, role, off: !f.excluded })
                    }
                  >
                    {!f.excluded && <Check />}
                  </button>
                  {f.remarks.length > 0 && <em>#{f.remarks.join(" · #")}</em>}
                </div>
              ))}
            </div>
            <div className="cr-line">
              <small>
                Выбрано {count} из {rows.length}.{" "}
                {ref
                  ? "До 6 образцов."
                  : "До 24 уникальных кадров. По 8 за запрос. Каждая группа оплачивается отдельно."}
              </small>
              {rows.length > 8 && (
                <button onClick={() => expand(!expanded)}>
                  {expanded ? "Свернуть" : "Все " + rows.length}
                </button>
              )}
            </div>
          </>
        )}
      </section>
      </details>
      {showDetails&&<details className="cr-fold">
        <summary>Критерии и этапы {state.coverage&&<span>{state.coverage.described} из {state.coverage.expected}</span>}</summary>
      {state.coverage && <section className="cr-coverage">
        <div className="cr-line"><b>{state.coverage.stage} · версия {state.coverage.rev}</b>
        <span>Описано {state.coverage.described} из {state.coverage.expected}</span></div>
        {!!state.coverage.unmatched && <p role="status">Не удалось связать с оригиналом: {state.coverage.unmatched}. Проверьте имена кадров и доступность эталонов.</p>}
        {state.coverage.focus && <p>{state.coverage.focus}</p>}
        <progress aria-label="Охват проверки" max={Math.max(1,state.coverage.expected)} value={state.coverage.described}/>
        <small>Принято {state.coverage.submitted} · актуально {state.coverage.matching} · без подтверждения {state.coverage.missing}</small>
        {!off && state.coverage.matching>0 && !narrow && <button disabled={busy||status.busy||offline||!hasKey||exhausted}
          onClick={()=>act({check:true,current:true})}>Проверить только этот этап · {Math.min(state.coverage.matching,24)} · платно</button>}
      </section>}
      {state.focus && <ReviewFocus focus={state.focus} evidence={state.evidence}/>}
      {!!state.quality?.length && <details className="cr-coverage cr-priorities">
        <summary>Осталось проверить · {state.quality.length}</summary>
        {state.quality.map(item=><div key={item.id}>
          <b>{item.state==="blocked"?"Заблокировано":"В работе"} · {item.target}</b>
          <p>{item.evidence}</p>
        </div>)}
      </details>}
      </details>}
      {!!history.length && (
        <details className="cr-fold">
          <summary>История проверок · {history.length}</summary>
          {history.map((h) => (
            <details key={h.id}>
              <summary>
                {new Date(h.created * 1000).toLocaleString("ru")} · {h.stage}{h.rev ? " · версия "+h.rev : ""} ·{" "}
                {labels[h.state]}{h.model && models[h.model] && " · "+models[h.model].title}
                {h.elapsedMs != null && " · "+(h.elapsedMs/1000).toFixed(1)+" с"}
                {h.frames>0 && " · "+h.frames+" фото"} · {h.state==="error" && h.cost>0 && "резерв "}{money(h.cost)}
              </summary>
              <p>{h.summary || h.answer}</p>
              {h.note && <small>{h.note}</small>}
              <ol>
                {Array.isArray(h.names) &&
                  h.names.map((n,i) => <li key={n}>{n} {h.views?.[i+1] && <small> · {h.views[i+1]}</small>}</li>)}
              </ol>
            </details>
          ))}
        </details>
      )}
      {index >= 0 && (
        <Viewer
          rows={rows}
          index={index}
          select={view}
          close={() => view(undefined)}
        />
      )}
    </div>
  );
}

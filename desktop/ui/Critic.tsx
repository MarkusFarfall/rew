import { priority, TechnicalReview, type Technical } from "./Technical";
import "./critic.css";
import { ApiRoute, useRoute } from "../../src/ApiRoute";
import { ModelSwitch } from "../../src/ModelSwitch";
import { models, type Model } from "../../src/nyx";
import { useEffect, useRef, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Check,
  Plus,
  SlidersHorizontal,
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
  views?:Record<string,string>;
  ideas?:string[];
  cost: number;
};
type Focus = {profile:string;rule:string;note:string;workflow?:string};
type Data = {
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

function ReviewFocus({focus,evidence,busy,save}:{focus:Focus;evidence:Data["evidence"];busy:boolean;save:(v:string)=>void}){
  const [draft,setDraft]=useState(focus.note);
  return <details className="cr-coverage cr-priorities">
    <summary style={{cursor:"pointer"}}>Что проверяем · <b>{focus.profile}</b> {focus.note && "· Свои критерии"}</summary>
    <p>{focus.rule}</p>
    {focus.workflow && <p>{focus.workflow}</p>}
    <label>На что обратить особое внимание
      <textarea style={{display:"block",width:"100%",margin:"8px 0",minHeight:72}} maxLength={600}
        placeholder="Например, сверить глубину посадки деталей и крепления с оригиналом"
        value={draft} onChange={e=>setDraft(e.target.value)}/>
    </label>
    <small>Сохранится для профиля «{focus.profile}» в этой рабочей папке. При проверке текст получит Nyxos, при продолжении — агент. Без ссылок и секретов.</small>
    <div className="cr-line">
      <button disabled={busy||draft.trim()===focus.note} onClick={()=>save(draft.trim())}>Сохранить критерии</button>
      {focus.note && <button disabled={busy} onClick={()=>save("")}>Забыть</button>}
    </div>
    {([["features","Карта деталей"],["tests","Проверки агента"]] as const).map(([k,title])=>
      evidence?.[k]?.length?<div key={k}><b>{title}</b><ul>{evidence[k]?.map((v,i)=><li key={i}>{v}</li>)}</ul></div>:null)}
  </details>
}

export function Critic({
  id,
  draft,
  connected,
}: {
  id: string;
  draft: (s: string) => void;
  connected: boolean;
}) {
  const [state, set] = useState<Data>(),
    [error, say] = useState(""),
    [offline, down] = useState(false),
    [busy, wait] = useState(false),
    [settings, adjust] = useState(false),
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
          drop(payload.paths);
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
  const listRef=useRef<HTMLElement>(null)
  if (!state)
    return (
      <p>
        {offline
          ? "Не удалось открыть журнал. Повторяем подключение…"
          : "Открываю журнал…"}
      </p>
    );
  const { prefs: p, status, remarks, history } = state;
  const save = (delta: Partial<Pref>) => act({ prefs: { ...p, ...delta } });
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
  const canRetry = latest?.state === "error" && latest.frames > 0 &&
    (latest.retryNames || latest.names).every(name => state.frames.some(f => f.role === "result" && f.name === name && f.selected && f.phase!=="stale"));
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
              {" · P"}{priority(r.severity)}{" · "}{({critical:"Критично",major:"Важно",minor:"Деталь",suggestion:"Идея"} as Record<string,string>)[r.severity || "major"]}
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
                  Не дефект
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
  return (
    <div className="cr">
      <section className="cr-head">
        <div className="cr-line">
          <h2>
            <ScanEye />
            Критик
          </h2>
          <div className="cr-switch" aria-label="Режим критика">
            {[
              ["off", "Выкл"],
              ["manual", "Вручную"],
              ["auto", "Авто"],
            ].map(([mode, name]) => (
              <button
                key={mode}
                disabled={busy || (!hasKey && mode!=="off")}
                aria-pressed={p.mode === mode}
                onClick={() => save({ mode })}
              >
                {name}
              </button>
            ))}
          </div>
          <button
            className="cr-budget"
            aria-label="Настройки критика"
            title="Настройки критика"
            aria-expanded={settings}
            onClick={() => adjust(!settings)}
          >
            <span>
              {money(state.spent)} <small>из {money(p.budget)}</small>
            </span>
            <SlidersHorizontal />
          </button>
        </div>
        {p.mode==="auto" && <div className="cr-line">
          <strong>Когда проверять</strong>
          <div className="cr-switch" aria-label="Частота проверок">
            {[["economy","Финал"],["balanced","Этапы и финал"],["strict","Все изменения"]].map(([cadence,label])=>
              <button key={cadence} disabled={busy || status.busy} aria-pressed={(p.cadence||"strict")===cadence}
                onClick={()=>save({cadence})}>{label}</button>)}
          </div>
        </div>}
        <div className="cr-routing">
            <div className="model-field">
              Модель критика
              <ModelSwitch label="Модель критика" value={p.model || "claude-haiku-5-5"}
                disabled={busy || status.busy} onChange={model => save({model})} />
            </div>
          <ApiRoute model={p.model || "claude-haiku-5-5"}/>
        </div>
        {settings && (
          <div className="cr-config">
            <label>
              <input type="checkbox" checked={!!p.compare} disabled={busy || status.busy}
                onChange={e=>save({compare:e.target.checked})}/>
              Сравнивать версии в Nyxos. Для v2_side.png автоматически добавится проверенный v1_side.png из той же задачи. Расход может вырасти.
            </label>
            <label>
              Что оценивать
              <select
                value={p.role}
                disabled={busy}
                onChange={(e) => save({ role: e.target.value })}
              >
                {[
                  "Авто",
                  "Арт-директор",
                  "Реализм",
                  "Анимация",
                  "Техническая проверка",
                  "Геймдизайн",
                  "Приёмка",
                ].map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </select>
            </label>
            <label>
              Строгость
              <select
                value={p.level}
                disabled={busy}
                onChange={(e) => save({ level: e.target.value })}
              >
                {["Мягкий", "Обычный", "Строгий"].map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </select>
            </label>
            <label>
              Бюджет задачи, $
              <input
                key={p.budget}
                type="number"
                step="0.001"
                min="0"
                max="10"
                defaultValue={p.budget / 1e6}
                disabled={busy}
                onKeyDown={(e) => {
                  if (e.key === "Enter") e.currentTarget.blur();
                }}
                onBlur={(e) => {
                  const v = e.currentTarget.valueAsNumber;
                  if (Math.round(v*1e6) === p.budget) return;
                  if (v >= 0 && v <= 10)
                    void save({ budget: Math.round(v * 1e6) });
                  else {
                    say("Укажите сумму от 0 до 10 долларов");
                    e.currentTarget.value = String(p.budget / 1e6);
                  }
                }}
              />
            </label>
            <label className="cr-check">
              <input
                type="checkbox"
                checked={p.auto_send}
                disabled={busy}
                onChange={(e) => save({ auto_send: e.target.checked })}
              />
              Автоматически передавать новые замечания агенту
            </label>
            <label className="cr-check">
              <input type="checkbox" checked={!!p.retry_paid} disabled={busy}
                onChange={e=>save({retry_paid:e.target.checked})}/>
              При таймауте или сбое шлюза разрешить один платный повтор через резервную модель
            </label>
            <small>Нужны оба ключа и включённый резерв в настройках API. Возможна оплата обеих попыток в пределах бюджета.</small>

            <small>
              Расход включает резерв на незавершённые запросы. Итог зависит от
              токенов. Если стоимость неизвестна, резерв остаётся.
            </small>
          </div>
        )}
        <small>
          {models[p.model || "claude-haiku-5-5"].title} через Nyxos получает задачу, недавнюю переписку, замеры и сечение при наличии, кадры и
          референсы из вложений задачи.{" "}
          {off
            ? "Сейчас ничего не отправляется."
            : p.mode === "auto"
              ? p.cadence==="economy" ? "Проверка при запросе на завершение. Превью и этапы без списаний."
              : p.cadence==="balanced" ? "Проверка новых кадров именованных этапов и финала."
              : "Проверка новых кадров на этапе или через минуту после последнего превью."
              : "Отправка только по кнопке проверки."}
        </small>
        {!off && (
          <div className="cr-line cr-state" data-failed={!status.busy && latest?.state === "error"}>
            {status.busy ? <LoaderCircle className="cr-spin" /> : <i />}
            <b>{status.text}</b>
            {!!pending.length&&<button onClick={()=>listRef.current?.scrollIntoView({block:"start"})}>К замечаниям · {pending.length} ↓</button>}
            <span>
              {idle === null
                ? ""
                : idle < 60
                  ? "Агент был на связи только что"
                  : "Последняя активность · " +
                    Math.floor(idle / 60) +
                    " мин назад"}
            </span>
          </div>
        )}
        {!off && exhausted && (
          <button onClick={() => adjust(true)}>
            Бюджет исчерпан · Настроить
          </button>
        )}
        {(error || offline || (!off && status.error)) && (
          <p role="alert">
            {error ||
              (offline ? "Связь со Studio потеряна. Повторяем…" : status.error)}
          </p>
        )}
        {!off && !status.busy && canRetry && latest && (
          <button disabled={busy || !hasKey || exhausted || offline}
            onClick={() => act({check: true, retry: latest.id})}>
            Повторить оставшиеся · {latest.retryNames?.length ?? latest.frames} · платно
          </button>
        )}
      </section>
      {state.focus && !off && <ReviewFocus key={JSON.stringify([id,state.focus.profile,state.focus.note])}
        focus={state.focus} evidence={state.evidence} busy={busy||offline}
        save={focusNote=>act({focusNote,profile:state.focus?.profile})}/>}
      <TechnicalReview scans={state.technical}/>
      {!!state.quality?.length && <details className="cr-coverage cr-priorities" open>
        <summary>Осталось проверить · {state.quality.length}</summary>
        {state.quality.map(item=><div key={item.id}>
          <b>{item.state==="blocked"?"Заблокировано":"В работе"} · {item.target}</b>
          <p>{item.evidence}</p>
        </div>)}
      </details>}
      {state.coverage && !off && <section className="cr-coverage">
        <div className="cr-line"><b>{state.coverage.stage} · версия {state.coverage.rev}</b>
        <span>Описано {state.coverage.described} из {state.coverage.expected}</span></div>
        {!!state.coverage.unmatched && <p role="status">Не удалось связать с оригиналом: {state.coverage.unmatched}. Проверьте имена кадров и доступность эталонов.</p>}
        {state.coverage.focus && <p>{state.coverage.focus}</p>}
        <progress aria-label="Охват проверки" max={Math.max(1,state.coverage.expected)} value={state.coverage.described}/>
        <small>Принято {state.coverage.submitted} · актуально {state.coverage.matching} · без подтверждения {state.coverage.missing}</small>
        {state.coverage.matching>0 && !narrow && <button disabled={busy||status.busy||offline||!hasKey||exhausted}
          onClick={()=>act({check:true,current:true})}>Проверить только этот этап · {Math.min(state.coverage.matching,24)} · платно</button>}
      </section>}
      {!off && state.focus && <div className="cr-coverage">
        <label><input type="checkbox" disabled={busy||status.busy||offline} checked={!!p.discover}
          onChange={e=>save({discover:e.target.checked})}/> Подхватывать кадры из renders этой задачи</label>
        {p.discover && <small>{p.mode!=="auto" || p.cadence==="economy" ? "Кадры попадут в список без фоновой проверки." : p.cadence==="balanced" ? "Если агент пропустил этап, Studio проверит до 4 кадров один раз за версию после 90 с тишины или 2 мин потока. Нужны два разных вида и два вызова. После 8 вызовов достаточно одного вида." : "Новые серии до 4 кадров отправляются в Nyxos после паузы в пределах бюджета."}</small>}
        <label><input type="checkbox" disabled={busy||status.busy||offline} checked={!!p.agent_refs}
          onChange={e=>save({agent_refs:e.target.checked})}/> Принимать референсы агента</label>
        <small>До 6 общедоступных изображений из отчёта агента отправятся в Nyxos с этапом агента. Вложения пользователя имеют приоритет. Расход может вырасти.</small>
        {!!state.agentOriginals?.length && <details><summary>Предложено агентом · {state.agentOriginals.length}</summary>
          <ul>{state.agentOriginals.map(n=><li key={n}>{n}</li>)}</ul></details>}
      </div>}
      {!off && !state.references && !state.agentOriginals?.length && state.focus && <div className="cr-line cr-coverage">
        <span>{p.agent_refs ? "Ждём фото от агента или от вас. Пока сходство с оригиналом не проверено." : "Оригинала нет. Для проверки сходства разрешите передавать найденные агентом фото в Nyxos или выберите свои."}</span>
        {!p.agent_refs && p.mode==="auto" && <button disabled={busy||status.busy||offline} onClick={()=>save({agent_refs:true})}>Разрешить до 6 фото за этап · расход может вырасти</button>}
        <button onClick={()=>{scope("reference");expand(false)}}>Выбрать референсы</button>
      </div>}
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
          <button
            className="primary"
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
            {status.busy ? "Проверяю…" : narrow ? "Проверить этап · "+stageCount : "Проверить выбор · " + state.selected + (state.selected>8 ? " · групп " + Math.ceil(state.selected/8) : "")}
          </button>
        </header>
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
      <section ref={listRef} className="cr-list">
        <h3>
          Замечания <span>{pending.length}</span>
        </h3>
        {pending.some(r=>r.released && !r.delivered) && (
          <p className="cr-summary">Агент ещё не получил все замечания. Он заберёт их при следующем обращении. Если чат завершился, продолжите задачу в новом чате.</p>
        )}
        {latest?.summary && <p className="cr-summary">{latest.summary}</p>}
        {!!latest?.ideas?.length && <details className="cr-coverage cr-priorities">
          <summary>По желанию · {latest.ideas.length}</summary>
          <small>Эти советы не требуют исправления и не отправлены агенту как задачи.</small>
          <ul>{latest.ideas.map((text,i)=><li key={i}>{text}</li>)}</ul>
        </details>}
        {pending.map(issue)}
        {!pending.length && (
          <small>
            {history.length
              ? "Открытых замечаний нет."
              : "После проверки здесь появятся замечания и способы их проверить."}
          </small>
        )}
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
      {!!history.length && (
        <details>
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

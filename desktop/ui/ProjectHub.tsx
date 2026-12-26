import { useState, useEffect } from "react";
import {
  Compass,
  Copy,
  Sparkles,
  ArrowUpRight,
  Check,
  KeyRound,
  Timer,
} from "lucide-react";
import { brief, Spec } from "../../src/tasks";
import { call } from "./api";
import { ProjectFiles } from "./ProjectFiles";
import "./hub.css";

type Result = {
  settings: { priority: string; budget: number; spent: number; auto: number };
  busy: boolean;
  error?: string;
  rev: number;
  tools: { tool: string; status: string; calls: number; seconds: number }[];
  history: {
    id: number;
    rev: number;
    kind: string;
    question: string;
    answer: string;
    cost: number;
    created: number;
  }[];
};
type Data = {
  spec?: Spec;
  task?: string;
  verified: string;
  next: string;
  state: string;
  scene?: string;
  requirements?: string[];
  issues?: string[];
  files?: string[];
  skills?: string[];
  plan?: { text: string; state: string }[];
};
const names: Record<string, string> = {
  summary: "Сводка и навыки",
  diagnose: "Разбор ошибок",
  ask: "Ответ Haiku",
  visual: "Проверка кадров",
};
const money = (n: number) => "$" + (n / 1e6).toFixed(6).replace(/0{1,4}$/, "");
const line = (x: unknown) => (typeof x === "string" ? x : JSON.stringify(x));
export function ProjectHub({
  id,
  data: d,
  connected,
  onDraft,
  frame,
}: {
  id: string;
  data: Data;
  connected: boolean;
  onDraft: (s: string) => void;
  frame?: string;
}) {
  const [state, set] = useState<Result>(),
    [priority, edit] = useState(""),
    [limit, budget] = useState("0.05"),
    [auto, toggle] = useState(false),
    [question, type] = useState(""),
    [key, enter] = useState(""),
    [status, say] = useState(""),
    [pending, wait] = useState(false),
    [ai, section] = useState(!!frame),
    [include, attach] = useState(!!frame);
  const [destination,setDestination]=useState<string>()
  useEffect(()=>{call("output_task",{id}).then(v=>setDestination(v.project||"Папка недоступна")).catch(e=>say(String(e)))},[id])
  const [keyState,shared]=useState("")
  useEffect(()=>{call<string>("nyx_status").then(shared).catch(()=>{})},[])
  const settings = state?.settings;
  const rows = state?.tools || [];
  const total = rows.reduce((s, r) => s + r.calls, 0);
  const issues = rows
    .filter((x) => ["failed", "unknown"].includes(x.status))
    .reduce((s, r) => s + r.calls, 0);
  const open =
    d.plan?.filter((x) => x.state !== "done").map((x) => x.text) || [];
  const next = [
    d.task,
    d.scene && "Сцена · " + line(d.scene),
    "По отчёту агента · " + line(d.verified),
    "Дальше · " + line(d.next),
    ...(d.requirements || []).map(line),
    ...open.map((x) => "□ " + x),
    ...(d.issues || []).map(line),
    settings?.priority && "Приоритет · " + settings.priority,
  ]
    .filter(Boolean)
    .join("\n");
  async function sync(mode = "read", extra = {}) {
    const v = await call<Result>("companion", { mode, id, ...extra });
    set(v);
    return v;
  }
  useEffect(() => {
    let alive = true;
    let timer: number;
    async function poll(first: boolean) {
      try {
        const v = await call<Result>("companion", { id });
        if (!alive) return;
        set(v);
        if (v.error && !v.settings.auto) toggle(false);
        if (first) {
          edit(v.settings.priority);
          budget(String(v.settings.budget / 1e6));
          toggle(!!v.settings.auto);
        }
        timer = window.setTimeout(() => poll(false), v.busy ? 1200 : 5000);
      } catch (e) {
        if (alive) say(String(e));
      }
    }
    poll(true);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [id]);
  async function act(fn: () => Promise<unknown>, note = "") {
    wait(true);
    say("");
    try {
      await fn();
      say(note);
    } catch (e) {
      say(String(e));
    } finally {
      wait(false);
    }
  }
  const ask = (kind: string) =>
    act(async () => {
      await sync("ask", {
        kind,
        question: kind === "ask" || kind === "visual" ? question : "",
        jpeg: kind === "visual" ? frame : undefined,
      });
      if (kind === "ask" || kind === "visual") {
        type("");
        attach(false);
      }
    });
  const copy = (text: string, connect = false) =>
    act(
      () => call("copy", { text, connect }),
      connect
        ? "Промт со строкой подключения скопирован. Вставьте в приватный чат."
        : "Скопировано",
    );
  const dirty =
    settings &&
    (auto !== !!settings.auto || Number(limit) !== settings.budget / 1e6);
  const disabled = !!dirty || pending || !settings || state?.busy;
  const prefs = (
    <div className="hub-row">
      <label>
        Лимит на задачу, ${" "}
        <input
          type="number"
          step=".01"
          min={0}
          max={10}
          value={limit}
          onChange={(e) => budget(e.target.value)}
        />
      </label>
      <label>
        <input
          type="checkbox"
          checked={auto}
          onChange={(e) => toggle(e.target.checked)}
        />{" "}
        Автосводки
      </label>
      <button
        disabled={pending || !settings || limit === ""}
        onClick={() =>
          act(
            () => sync("save", { priority, limit: Number(limit), auto }),
            "Настройки задачи сохранены",
          )
        }
      >
        <Check />
        Сохранить
      </button>
    </div>
  );
  return (
    <div className="hub">
      <div className="hub-row hub-tabs">
        <button aria-pressed={!ai} onClick={() => section(false)}>
          <Compass />
          Проект
        </button>
        <button aria-pressed={ai} onClick={() => section(true)}>
          <Sparkles />
          Haiku 5.5
        </button>
        <small>
          {settings?.auto ? "Автосводки включены · " : ""}Версия{" "}
          {state?.rev || "…"}
        </small>
      </div>
      {status && <p role="status">{status}</p>}
      {!ai ? (
        <>
          <section className="hub-card">
            <h3>Где остановились</h3>
            <p>{line(d.verified)}</p>
            <strong>Следующий шаг</strong>
            <p>{line(d.next)}</p>
            <div className="hub-row">
              {d.spec && d.state !== "done" && (
                <button
                  className="primary"
                  disabled={!connected || pending}
                  onClick={() =>
                    copy(
                      brief(
                        { ...d.spec!, paid: false },
                        id,
                        "{{BRIDGE_CONNECT}}",
                        false,
                        true,
                      ),
                      true,
                    )
                  }
                >
                  <Copy />
                  Продолжить в новом чате
                </button>
              )}
              <button onClick={() => copy(next)}>Скопировать сводку</button>
            </div>
          </section>
          <section className="hub-card">
            <h3>Приоритет для агента</h3>
            <textarea
              value={priority}
              maxLength={800}
              rows={2}
              placeholder="Сначала проверить двери и ручки в Play Mode…"
              onChange={(e) => edit(e.target.value)}
            />
            <div className="hub-row">
              <small>Передаётся при чтении сводки или продолжении.</small>
              <button
                disabled={!settings || pending}
                onClick={() =>
                  act(
                    () =>
                      sync("save", {
                        priority,
                        limit: settings!.budget / 1e6,
                        auto: !!settings!.auto,
                      }),
                    "Приоритет сохранён",
                  )
                }
              >
                Сохранить
              </button>
            </div>
            {priority && (
              <button
                disabled={!["prepared", "active"].includes(d.state)}
                onClick={() => onDraft(priority)}
              >
                В черновик диалога <ArrowUpRight />
              </button>
            )}
          </section>
          <section className="hub-card">
            <h3>Задача и требования</h3>
            <p>{line(d.task)}</p>
            {d.spec?.source && (
              <small>
                Исходная работа · {d.spec.source.id} · версия{" "}
                {d.spec.source.rev}
              </small>
            )}
            {d.scene && <p>Сцена · {line(d.scene)}</p>}
            {d.plan?.map((x, i) => (
              <div key={i}>
                {x.state === "done" ? "✓" : x.state === "blocked" ? "!" : "○"}{" "}
                {x.text}
              </div>
            ))}
            {d.requirements?.map((x, i) => <div key={i}>• {line(x)}</div>)}
            {d.issues?.map((x, i) => <div key={i}>⚠ {line(x)}</div>)}
            {d.skills?.length ? (
              <small>{d.skills.map(line).join(" · ")}</small>
            ) : null}
          </section>
          <section className="hub-card">
            <h3>Результаты</h3>
            <small>Папка для новых отдельных результатов</small><code>{destination}</code>
            <button onClick={()=>act(async()=>{const v=await call("output_task",{id,prepare:true});if(!v.project)throw Error("Папка недоступна");setDestination(v.project);await call("reveal_output",{path:v.project})})}>Создать или показать в проводнике</button>
            <ProjectFiles task={id} value={d.files || []} />
          </section>
          <section className="hub-card">
            <h3>
              <Timer /> {total} вызовов · {issues} с ошибкой или без
              подтверждения
            </h3>
            {rows.map((r, i) => (
              <div className="hub-stat" key={i}>
                <span>
                  {r.tool}
                  <small> · {r.status}</small>
                </span>
                <b>×{r.calls}</b>
                <span>{r.seconds ?? "—"} с</span>
              </div>
            ))}
            <small>
              До 24 последних групп вызовов. Указано суммарное время каждой
              группы.
            </small>
          </section>
        </>
      ) : (
        <>
          <section className="hub-card">
            <h3>Помощник Studio</h3>
            <small>
              Отвечает по истории этой задачи, даже если основной чат закрыт. Не
              изменяет проект.
            </small>
            <textarea
              rows={2}
              value={question}
              maxLength={1400}
              placeholder="Что осталось проверить?"
              onChange={(e) => type(e.target.value)}
            />
            {include && frame && (
              <>
                <img
                  alt="Лист для отправки"
                  src={"data:image/jpeg;base64," + frame}
                />
                <button onClick={() => attach(false)}>Убрать кадры</button>
              </>
            )}
            <small>
              Nyxos получит текст задачи, этапы, приоритет, последние сообщения
              и статистику.{" "}
              {include
                ? "Кнопка проверки отправит также показанный лист."
                : "Файлы проекта не отправляются."}{" "}
              Сводки доступны агенту при продолжении. Уберите секреты.
            </small>
            <div className="hub-row">
              <button
                className="primary"
                disabled={disabled || (!include && !question.trim())}
                onClick={() => ask(include ? "visual" : "ask")}
              >
                <Sparkles />
                {include ? "Отправить кадры в Nyxos" : "Спросить"}
              </button>
              <button disabled={disabled} onClick={() => ask("summary")}>
                Обновить сводку
              </button>
              <button disabled={disabled} onClick={() => ask("diagnose")}>
                Разобрать ошибки
              </button>
            </div>
            {state?.busy && <p role="status">Haiku анализирует задачу…</p>}
            {state?.error && <p role="alert">{state.error}</p>}
          </section>
          <section className="hub-card">
            <div className="hub-row">
              <b>Расход с резервом</b>
              <small>
                {money(settings?.spent || 0)} из {money(settings?.budget || 0)}
              </small>
            </div>
            <progress
              max={settings?.budget || 1}
              value={settings?.spent || 0}
            />
            <details>
              <summary>
                <KeyRound /> {keyState==="saved"?"Общий ключ Windows подключён":keyState==="session"?"Общий ключ активен до выхода":"Ключ Nyxos"} · бюджет
              </summary>
              <small>
                Всем задачам доступен один ключ Nyxos. «Запомнить» сохраняет его в Windows. Автосводка отправляет текст при новой версии, пока
                Studio открыта, не чаще раза в 4 минуты. При неизвестной
                стоимости резерв сохраняется. Лимит расчётный.
              </small>
              <div className="hub-row">
                <input
                  type="password"
                  autoComplete="off"
                  placeholder={keyState==="empty"?"Ключ Nyxos":"Заменить общий ключ"}
                  value={key}
                  onChange={(e) => enter(e.target.value)}
                />
                <button
                  disabled={pending || (!key && keyState!=="session")}
                  onClick={() =>
                    act(async () => {
                      await call("nyx_save", { key:key.trim()||await call("nyx_read") });shared("saved");
                      enter("");
                    }, "Ключ сохранён")
                  }
                >
                  Запомнить
                </button>
                <button
                  disabled={pending}
                  onClick={() =>
                    act(async () => {
                      await call("nyx_delete");shared("empty");
                      toggle(false);
                      await sync();
                      enter("");
                    }, "Ключ удалён")
                  }
                >
                  Удалить для всех задач
                </button>
              </div>
              {prefs}
              {dirty && <small>Сохраните изменения перед запросом.</small>}
            </details>
          </section>
          {state?.history.map((x) => (
            <section className="hub-card" key={x.id}>
              <small>
                {names[x.kind]} · версия {x.rev} ·{" "}
                {new Date(x.created * 1000).toLocaleString("ru")} ·{" "}
                {money(x.cost)}
              </small>
              {x.question && <b>{x.question}</b>}
              <p>{x.answer}</p>
              <div className="hub-row">
                <button onClick={() => copy(x.answer)}>
                  <Copy />
                  Скопировать
                </button>
                {["active", "prepared"].includes(d.state) && (
                  <button
                    onClick={() =>
                      onDraft(
                        "Проверь предположения Haiku по проекту.\n" + x.answer,
                      )
                    }
                  >
                    В черновик агенту <ArrowUpRight />
                  </button>
                )}
              </div>
            </section>
          ))}
        </>
      )}
    </div>
  );
}

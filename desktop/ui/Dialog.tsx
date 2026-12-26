import { useEffect, useState, useRef } from "react";
import { FrameReview } from "./FrameReview";
import { call } from "./api";
import { makeId } from "../../src/tasks";
import { sensitive } from "../../src/nyx";
const kinds: Record<string, string> = {
  message: "Сообщение",
  change: "Изменение",
  urgent: "Срочно",
  preview: "Покажи результат",
  save: "Сохрани",
  pause: "Пауза",
  continue: "Продолжай",
  stop: "Заверши работу",
};
type Message = {
  seq: number;
  kind: string;
  body: string;
  created: number;
  delivered?: number;
  parent?: number;
};
type Thread = {
  id: string;
  data: {
    state: string;
    verified: string;
    next: string;
    files?: string[];
    requirements?: string[];
  };
  diagnostics?: {
    since?: {mark:boolean;calls:number;failed:number;unknown:number};
    started: number | null;
    calls: {
      id: number;
      started: number;
      status: string;
      tool: string;
      seconds: number | null;
      http: number | null;
      request_bytes: number | null;
      reason: string | null;
    }[];
  };
  timeline?: {
    rev: number;
    ts: number;
    state: string;
    verified: string;
    next: string;
  }[];
  messages: Message[];
  pending: number[];
};
function Diagnostics({ task }: { task: Thread }) {
  const [only, filter] = useState(false),
    [path, set] = useState("");
  const d = task.diagnostics;
  const calls = d?.calls || [];
  const latest = calls[0];
  const idle = latest
    ? Math.max(0, Math.floor((Date.now() - latest.started) / 60000))
    : 0;
  return (
    <div className="nt-plan">
      {d?.since && <p><b>{d.since.mark ? "После отметки прогресса" : "С начала сессии"}</b> · вызовов {d.since.calls} · ошибок {d.since.failed} · без подтверждения {d.since.unknown}</p>}
      {d?.started && task.data.state === "active" && (
        <p>
          С начала сессии · {Math.floor((Date.now() - d.started) / 60000)} мин.{" "}
          {latest && "Последний вызов начат " + idle + " мин назад."}{" "}
          {idle >= 10 &&
            latest.status !== "running" &&
            "Нет новых вызовов. Если чат закрылся, откройте «Мои работы» → «Продолжить в чате»."}
        </p>
      )}
      <div className="controls">
        <button aria-pressed={only} onClick={() => filter(!only)}>
          {only ? "Все вызовы" : "Только сбои"}
        </button>
        <button
          onClick={() =>
            call<string>("report", { id: task.id })
              .then(set)
              .catch((e) => set(String(e)))
          }
        >
          Сохранить отчёт JSON
        </button>
      </div>
      <p>
        {path ||
          "Последние 80 вызовов. В отчёте до 1000 записей без кода, ответов и переписки."}
      </p>
      {calls
        .filter((c) => !only || ["failed", "unknown"].includes(c.status))
        .map((c) => (
          <article
            key={c.id}
            style={{
              padding: "10px 0",
              borderBottom: "1px solid var(--border)",
            }}
          >
            <b>
              №{c.id} · {new Date(c.started).toLocaleTimeString("ru")} · {c.tool}
            </b>
            <p>
              {
                (
                  {
                    returned: "Ответ получен",
                    failed: "Ошибка",
                    running: "Выполняется",
                    unknown: "Результат неизвестен",
                  } as Record<string, string>
                )[c.status]
              }{" "}
              {c.status === "running" && " · " + Math.max(0,Math.floor((Date.now()-c.started)/1000)) + " с с начала запроса"}{" "}
              {c.seconds != null && " · " + c.seconds + " с"}{" "}
              {c.http ? " · HTTP " + c.http : ""}{" "}
              {c.request_bytes != null && " · " + c.request_bytes + " Б"}{" "}
              {c.reason && c.reason !== "ok" ? " · " + c.reason : ""}
            </p>
          </article>
        ))}
    </div>
  );
}
function Preview({ name }: { name: string }) {
  const [src, set] = useState("");
  useEffect(() => {
    call("preview", { name, group: "" })
      .then((x) => set(x.image))
      .catch(() => set(""));
  }, [name]);
  return src ? (
    <img
      style={{ display: "block", maxWidth: "100%", maxHeight: 280 }}
      src={src}
      alt={name}
    />
  ) : null;
}
export function Updates({ running }: { running: boolean }) {
  const [error, fail] = useState(""),
    [busy, wait] = useState(false);
  const [v, set] = useState("");
  useEffect(() => {
    call<string>("updates")
      .then((x) => set(x || ""))
      .catch(() => {});
  }, []);
  return typeof v === "string" &&
    v &&
    v.localeCompare("4.1.0", undefined, { numeric: true }) > 0 ? (
    <p className="warn">
      Доступна Studio {v}{" "}
      {running ? (
        "· Сначала остановите мост"
      ) : (
        <button
          disabled={busy}
          onClick={async () => {
            if (
              !window.confirm(
                "Скачать и проверить обновление, скопировать Workspace и закрыть Studio для установки?",
              )
            )
              return;
            wait(true);
            try {
              await call("upgrade", { version: v });
            } catch (e) {
              fail(String(e));
              wait(false);
            }
          }}
        >
          {busy ? "Подготовка…" : "Обновить"}
        </button>
      )}{" "}
      {error}
    </p>
  ) : null;
}
export default function Dialog({
  start,
  focus,
  onSelect,
  seen,
}: {
  start: () => void;
  focus: string;
  onSelect: (id: string) => void;
  seen: (id: string, n: number) => void;
}) {
  const [tab, view] = useState("Диалог"),
    [search, filter] = useState("");
  const [list, set] = useState<
      { project: string; title: string; state: string }[]
    >([]),
    [id, select] = useState(focus),
    [thread, load] = useState<Thread>(),
    [kind, pick] = useState("message"),
    [text, write] = useState(""),
    [busy, wait] = useState(false),
    [error, fail] = useState("");
  const feed = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let alive = true,
      reading = false;
    async function tick() {
      if (reading) return;
      reading = true;
      try {
        const rows = await call("projects");
        if (!alive) return;
        set(rows);
        if (!id && rows.length)
          select(
            (rows.find((x: any) => x.state === "active") || rows[0]).project,
          );
        if (id) {
          const data = await call("dialog", { id });
          if (alive) load(data);
        }
      } catch {
        if (alive)
          fail(
            "Диалог доступен при подключении к собственному мосту Studio 4.",
          );
      } finally {
        reading = false;
      }
    }
    tick();
    const timer = setInterval(tick, 3000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [id]);
  const t = thread?.id === id ? thread : undefined;
  const messages = t?.messages || [];
  useEffect(() => {
    if (feed.current) feed.current.scrollTop = feed.current.scrollHeight;
  }, [messages.at(-1)?.seq, id, tab]);
  const latest = Math.max(
    0,
    ...messages.filter((m) => !kinds[m.kind]).map((m) => m.seq),
  );
  useEffect(() => {
    if (tab === "Диалог" && !document.hidden) seen(id, latest);
  }, [id, latest, tab]);
  const body =
    text.trim() ||
    (["message", "change", "urgent"].includes(kind) ? "" : kinds[kind]);
  async function send() {
    if (!body || busy || !t) return;
    if (sensitive(body)) return fail("Уберите ключи из сообщения.");
    wait(true);
    try {
      load(
        await call("dialog", {
          id,
          kind,
          text: body,
          nonce: makeId().slice(2) + makeId().slice(2),
        }),
      );
      write("");
      pick("message");
      fail("");
    } catch {
      fail(
        "Сообщение не отправлено. Проверьте состояние задачи и отсутствие ключей.",
      );
    } finally {
      wait(false);
    }
  }
  return (
    <section className="conversation">
      {error && <p role="alert">{error}</p>}
      {!list.length ? (
        <div>
          <h2>Начните с новой задачи</h2>
          <p>
            Включите «Запомнить задачу» и передайте промт агенту с клиентом 10.
            После подключения здесь появятся его сообщения.
          </p>
          <button onClick={start}>Новая задача</button>
        </div>
      ) : (
        <>
          <div className="task-choice">
            <input
              placeholder="Фильтр задач"
              value={search}
              onChange={(e) => filter(e.target.value)}
            />
            <select
              aria-label="Задача для диалога"
              value={id}
              disabled={busy}
              onChange={(e) => {
                select(e.target.value);
                onSelect(e.target.value);
                view("Диалог");
                write("");
                pick("message");
                fail("");
              }}
            >
              {list
                .filter(
                  (r) =>
                    r.project === id ||
                    [r.title, r.project]
                      .join(" ")
                      .toLowerCase()
                      .includes(search.toLowerCase()),
                )
                .map((r) => (
                  <option key={r.project} value={r.project}>
                    {r.title} · {r.project}
                  </option>
                ))}
            </select>
          </div>
          {t && (
            <>
              <details>
                <summary>
                  Прогресс ·{" "}
                  {(
                    {
                      active: "Сессия открыта",
                      prepared: "Ожидает агента",
                      done: "Готово",
                      blocked: "Прервана",
                    } as Record<string, string>
                  )[t.data.state] || t.data.state}{" "}
                  · В очереди {t.pending.length}
                </summary>
                <p>Проверено · {String(t.data.verified)}</p>
                <p>Далее · {String(t.data.next)}</p>
                {["requirements", "files"].map((k) => {
                  const items = t.data[k as "files"];
                  return Array.isArray(items) && items.length ? (
                    <p key={k}>
                      {k === "files" ? "Файлы" : "Этапы"} ·{" "}
                      {items.map(String).join(" · ")}
                    </p>
                  ) : null;
                })}
              </details>
              <div className="switcher">
                {["Диалог", "Этапы", "Превью", "Диагностика"].map((label) => (
                  <button
                    key={label}
                    aria-pressed={label === tab}
                    onClick={() => view(label)}
                  >
                    {label}
                  </button>
                ))}
              </div>
              {tab === "Диагностика" ? (
                <Diagnostics key={id} task={t} />
              ) : tab === "Этапы" ? (
                <div className="timeline">
                  {t.timeline?.map((r) => (
                    <article key={r.rev}>
                      <time>
                        v{r.rev} · {new Date(r.ts / 1e6).toLocaleString("ru")}
                      </time>
                      <h3>{String(r.verified || "Начало работы")}</h3>
                      <p>{String(r.next || "")}</p>
                    </article>
                  ))}
                </div>
              ) : tab === "Превью" ? (
                <>
                <FrameReview key={id}/>
                <div className="shots">
                  {!messages.some((m) => m.kind === "image") && (
                    <p>
                      Запросите превью в диалоге. Агент должен отправить
                      изображение через session image.
                    </p>
                  )}
                  {messages
                    .filter((m) => m.kind === "image")
                    .reverse()
                    .map((m) => (
                      <figure key={m.seq}>
                        <Preview name={m.body} />
                        <figcaption>
                          {m.body} ·{" "}
                          {new Date(m.created * 1000).toLocaleString("ru")}
                        </figcaption>
                      </figure>
                    ))}
                </div>
                </>
              ) : (
                <>
                  <div ref={feed} className="mail">
                    {!messages.length && (
                      <p>
                        Агент проверяет сообщения после команд. Во время рендера
                        ответ может задержаться. Закрытый чат не получает
                        уведомлений.
                      </p>
                    )}
                    {messages.map((m) => {
                      const user = !!kinds[m.kind];
                      return (
                        <div key={m.seq} className={user ? "mine" : ""}>
                          <small>
                            {user
                              ? "Вы · " + kinds[m.kind]
                              : m.parent
                                ? "Ответ на №" + m.parent
                                : "Агент"}{" "}
                            ·{" "}
                            {new Date(m.created * 1000).toLocaleTimeString(
                              "ru",
                            )}{" "}
                            {user && " · №" + m.seq}
                          </small>
                          <div>{m.body}</div>
                          {m.kind === "image" && <Preview name={m.body} />}
                          {user && (
                            <small>
                              {messages.some((x) => x.parent === m.seq)
                                ? "Получен ответ"
                                : m.delivered
                                  ? "Доставлено клиенту"
                                  : "В очереди"}
                            </small>
                          )}
                        </div>
                      );
                    })}
                  </div>
                  {["prepared", "active"].includes(t.data.state) ? (
                    <>
                      <div className="controls">
                        {Object.entries(kinds).map(([v, n]) => (
                          <button
                            key={v}
                            disabled={busy}
                            aria-pressed={kind === v}
                            onClick={() => pick(v)}
                          >
                            {n}
                          </button>
                        ))}
                      </div>
                      <div className="compose">
                        <textarea
                          disabled={busy}
                          maxLength={2400}
                          placeholder="Сообщение агенту · Ctrl + Enter"
                          value={text}
                          onChange={(e) => write(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.ctrlKey && e.key === "Enter") send();
                          }}
                        />
                        <button disabled={!body || busy} onClick={send}>
                          Отправить
                        </button>
                      </div>
                      <small>
                        Команды выполняет агент при следующей проверке. После
                        паузы может потребоваться новый чат через «Мои работы».
                      </small>
                    </>
                  ) : (
                    <p>
                      Сессия закрыта. Продолжение доступно в «Моих работах».
                    </p>
                  )}
                </>
              )}
            </>
          )}
        </>
      )}
    </section>
  );
}

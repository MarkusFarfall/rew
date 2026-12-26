import { useEffect, useState, useRef } from "react";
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
  messages: Message[];
  pending: number[];
};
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
export function Updates() {
  const [v, set] = useState("");
  useEffect(() => {
    call<string>("updates")
      .then((x) => set(x || ""))
      .catch(() => {});
  }, []);
  return v && v.localeCompare("3.0.0", undefined, { numeric: true }) > 0 ? (
    <p className="warn">
      Доступна Studio {v} · GitHub / MarkusFarfall / rew / Releases
    </p>
  ) : null;
}
export default function Dialog({ start }: { start: () => void }) {
  const [list, set] = useState<
      { project: string; title: string; state: string }[]
    >([]),
    [id, select] = useState(""),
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
            "Диалог доступен при подключении к собственному мосту Studio 3.",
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
  }, [messages.at(-1)?.seq, id]);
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
            Включите «Запомнить задачу» и передайте промт агенту с клиентом 9.
            После подключения здесь появятся его сообщения.
          </p>
          <button onClick={start}>Новая задача</button>
        </div>
      ) : (
        <>
          <select
            aria-label="Задача для диалога"
            value={id}
            disabled={busy}
            onChange={(e) => {
              select(e.target.value);
              write("");
              pick("message");
              fail("");
            }}
          >
            {list.map((r) => (
              <option key={r.project} value={r.project}>
                {r.title} · {r.project}
              </option>
            ))}
          </select>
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
                        · {new Date(m.created * 1000).toLocaleTimeString("ru")}{" "}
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
                    Команды выполняет агент при следующей проверке. После паузы
                    может потребоваться новый чат через «Мои работы».
                  </small>
                </>
              ) : (
                <p>Сессия закрыта. Продолжение доступно в «Моих работах».</p>
              )}
            </>
          )}
        </>
      )}
    </section>
  );
}

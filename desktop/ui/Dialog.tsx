import {
  Compass,
  Activity,
  ArrowDown,
  ArrowRight,
  ArrowUp,
  Bot,
  Check,
  CheckCheck,
  ChevronDown,
  Clock3,
  Copy,
  FolderOpen,
  Images,
  ListChecks,
  MessageCircle,
  MessagesSquare,
  PanelLeft,
  Plus,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { useLayoutEffect } from "react";
import type { Feed } from "./Alerts";
import { ProjectFiles } from "./ProjectFiles";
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
  rev: number;
  id: string;
  data: {
    close_request?: string;
    state: string;
    verified: string;
    next: string;
    files?: string[];
    requirements?: string[];
    plan?: { text: string; state: "done" | "doing" | "blocked" | "todo" }[];
  };
  diagnostics?: {
    since?: { mark: boolean; calls: number; failed: number; unknown: number };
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
    close_request?: string;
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
      {d?.since && (
        <p>
          <b>{d.since.mark ? "После отметки прогресса" : "С начала сессии"}</b>{" "}
          · вызовов {d.since.calls} · ошибок {d.since.failed} · без
          подтверждения {d.since.unknown}
        </p>
      )}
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
      {(!calls.length ||
        (only &&
          !calls.some((c) => ["failed", "unknown"].includes(c.status)))) && (
        <p>
          {only
            ? "Сбоев в последних вызовах нет."
            : "Вызовов редактора пока нет."}
        </p>
      )}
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
              №{c.id} · {new Date(c.started).toLocaleTimeString("ru")} ·{" "}
              {c.tool}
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
              {c.status === "running" &&
                " · " +
                  Math.max(0, Math.floor((Date.now() - c.started) / 1000)) +
                  " с с начала запроса"}{" "}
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
type Row = {
  project: string;
  title: string;
  state: string;
  ts: number;
  rev: number;
};
const drafts = new Map<string, { text: string; kind: string }>();
const titles: Record<string, string> = {
  active: "В работе",
  prepared: "Ожидает агента",
  done: "Завершено",
  blocked: "На паузе",
};
import { ProjectHub } from "./ProjectHub";
import { Critic } from "./Critic";
const tabs = [
  "Диалог",
  "Проект",
  "Критик",
  "Этапы",
  "Файлы",
  "Превью",
  "Диагностика",
];
const icons = [
  MessageCircle,
  Compass,
  Bot,
  ListChecks,
  FolderOpen,
  Images,
  Activity,
];
const clock = (s: number) =>
  new Date(s * 1000).toLocaleTimeString("ru", {
    hour: "2-digit",
    minute: "2-digit",
  });
const day = (s: number) =>
  new Date(s * 1000).toLocaleDateString("ru", {
    day: "numeric",
    month: "long",
    year: "numeric",
  });
export default function Dialog({
  start,
  focus,
  onSelect,
  seen,
  unread,
  monitor,
  connected,
  works,
}: {
  start: () => void;
  focus: string;
  onSelect: (id: string) => void;
  seen: (id: string, n: number) => void;
  unread: string[];
  monitor?: Feed;
  connected: boolean;
  works: () => void;
}) {
  const [list, set] = useState<Row[]>(),
    [id, select] = useState(focus),
    [thread, load] = useState<Thread>(),
    [search, filter] = useState(""),
    [sheet, setSheet] = useState<{ id: string; jpeg: string }>(),
    [tab, view] = useState("Диалог"),
    [error, fail] = useState(""),
    [menu, showMenu] = useState(false),
    [busy, wait] = useState(false),
    [offline, readError] = useState(false),
    [rail, toggle] = useState(() => window.innerWidth > 1070),
    [find, query] = useState(""),
    [finding, searching] = useState(false),
    [bottom, pin] = useState(true),
    [copied, copy] = useState(0),
    [zoom, expand] = useState(""),
    [draft, update] = useState(
      drafts.get(focus) || { text: "", kind: "message" },
    );
  const { text, kind } = draft;
  const feed = useRef<HTMLDivElement>(null),
    input = useRef<HTMLTextAreaElement>(null),
    follow = useRef(true),
    revision = useRef(0);
  const selected = list?.find((x) => x.project === id),
    t = thread?.id === id ? thread : undefined;
  const messages = t?.messages || [],
    last = messages.at(-1)?.seq;
  const visible = messages.filter(
    (m) => !find || m.body.toLowerCase().includes(find.toLowerCase()),
  );
  const latest = Math.max(
    0,
    ...messages.filter((m) => !kinds[m.kind]).map((m) => m.seq),
  );
  const run = monitor?.runs.find((r) => r.task === id);
  const editable = t && ["active", "prepared"].includes(t.data.state);
  const body =
    text.trim() ||
    (["message", "change", "urgent"].includes(kind) ? "" : kinds[kind]);
  const rows =
    list?.filter((x) =>
      (x.title + " " + x.project).toLowerCase().includes(search.toLowerCase()),
    ) || [];
  function change(v: typeof draft) {
    update(v);
    drafts.set(id, v);
  }
  function choose(key: string) {
    if (busy) return;
    revision.current++;
    select(key);
    onSelect(key);
    view("Диалог");
    update(drafts.get(key) || { text: "", kind: "message" });
    showMenu(false);
    fail("");
    query("");
    searching(false);
    follow.current = true;
    pin(true);
    copy(0);
    if (window.innerWidth <= 1070) toggle(false);
  }
  useEffect(() => {
    let alive = true,
      reading = false;
    async function tick() {
      if (reading || document.hidden) return;
      reading = true;
      const stamp = revision.current;
      try {
        const all = await call<Row[]>("projects");
        if (!alive || stamp !== revision.current) return;
        set(all);
        if (!id && all.length) {
          choose((all.find((x) => x.state === "active") || all[0]).project);
          return;
        }
        if (id) {
          const data = await call<Thread>("dialog", { id });
          if (alive && stamp === revision.current) load(data);
        }
        if (alive) readError(false);
      } catch {
        if (alive) readError(true);
      } finally {
        reading = false;
      }
    }
    tick();
    const timer = setInterval(tick, 3000);
    document.addEventListener("visibilitychange", tick);
    return () => {
      alive = false;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [id]);
  useEffect(() => {
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        if (zoom) expand("");
        else if (menu) showMenu(false);
        else if (finding) {
          searching(false);
          query("");
        } else if (window.innerWidth <= 1070) toggle(false);
      }
    };
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [zoom, menu, finding]);
  function end() {
    const f = feed.current;
    if (f) f.scrollTop = f.scrollHeight;
    follow.current = true;
    pin(true);
  }
  useLayoutEffect(() => {
    if (follow.current && !find) end();
  }, [id, last, tab, find, !!t]);
  useLayoutEffect(() => {
    const el = feed.current;
    if (!el) return;
    const observer = new ResizeObserver(() => {
      if (follow.current && !find) end();
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, [id, tab, !!t, find]);
  useLayoutEffect(() => {
    const a = input.current;
    if (a) {
      a.style.height = "auto";
      a.style.height = Math.min(114, a.scrollHeight) + "px";
    }
  }, [text, tab, id, !!t]);
  useEffect(() => {
    function read() {
      if (tab === "Диалог" && bottom && !find && !document.hidden && latest)
        seen(id, latest);
    }
    read();
    document.addEventListener("visibilitychange", read);
    return () => document.removeEventListener("visibilitychange", read);
  }, [id, latest, tab, bottom, find]);
  async function send() {
    if (!body || busy || !editable) return;
    if (sensitive(body)) return fail("Уберите ключи из сообщения.");
    wait(true);
    revision.current++;
    try {
      const data = await call<Thread>("dialog", {
        id,
        kind,
        text: body,
        nonce: makeId().slice(2) + makeId().slice(2),
      });
      revision.current++;
      follow.current = true;
      pin(true);
      query("");
      searching(false);
      load(data);
      change({ text: "", kind: "message" });
      fail("");
    } catch {
      fail("Не удалось отправить. Текст сохранён. Проверьте статус задачи.");
    } finally {
      wait(false);
      requestAnimationFrame(() => input.current?.focus());
    }
  }
  function image(name: string) {
    return (
      <button className="dm-thumb" onClick={() => expand(name)}>
        <Preview name={name} />
        <span>{name}</span>
      </button>
    );
  }
  if (!list?.length)
    return (
      <section className="dm-blank">
        <MessagesSquare />
        <h2>
          {offline
            ? "Диалог недоступен"
            : list
              ? "Здесь появится переписка"
              : "Загружаем задачи…"}
        </h2>
        <p>
          {offline
            ? "Проверьте подключение к собственному мосту Studio."
            : "Создайте задачу с историей и передайте промт агенту. Его ответы и превью появятся здесь."}
        </p>
        <button className="primary" onClick={start}>
          <Plus />
          Новая задача
        </button>
      </section>
    );
  return (
    <div className={"dm-shell " + (rail ? "with-rail" : "")}>
      {rail && (
        <>
          <button
            className="dm-shade"
            aria-label="Закрыть список"
            onClick={() => toggle(false)}
          />
          <div className="dm-rail">
            <div className="dm-row">
              <strong>Задачи</strong>
              <span>{list.length}</span>
              <div className="flex" />
              <button title="Новая задача" onClick={start}>
                <Plus />
              </button>
            </div>
            <label className="dm-filter">
              <Search />
              <input
                placeholder="Найти задачу"
                value={search}
                onChange={(e) => filter(e.target.value)}
              />
            </label>
            <div className="dm-scroll">
              {rows.map((r) => (
                <button
                  className="dm-item"
                  key={r.project}
                  aria-current={r.project === id}
                  disabled={busy}
                  onClick={() => choose(r.project)}
                >
                  <span>
                    <i data-state={r.state} />
                    {unread.includes(r.project)
                      ? "Новый ответ"
                      : titles[r.state] || r.state}
                    <time>
                      {r.ts
                        ? new Date(r.ts / 1e6).toLocaleDateString("ru", {
                            day: "numeric",
                            month: "short",
                          })
                        : ""}
                    </time>
                  </span>
                  <b>{r.title || r.project}</b>
                  {drafts.get(r.project)?.text && <em>Черновик</em>}
                </button>
              ))}
              {!rows.length && <p>Задач не найдено</p>}
            </div>
          </div>
        </>
      )}
      <div className="dm-room">
        <div className="dm-row dm-title">
          <button
            aria-label="Список задач"
            title="Список задач"
            onClick={() => toggle(!rail)}
          >
            <PanelLeft />
          </button>
          <div className="dm-subject">
            <h2 title={selected?.title}>{selected?.title || id}</h2>
            <span>
              <i data-state={run?.warning ? "blocked" : selected?.state} />
              {run?.warning
                ? "Долгая пауза"
                : run?.busy
                  ? "Редактор выполняет запрос"
                  : run
                    ? "На связи · " +
                      (run.seconds < 60
                        ? "только что"
                        : Math.floor(run.seconds / 60) + " мин назад")
                    : selected?.state === "active"
                      ? "Сессия открыта"
                      : titles[selected?.state || ""]}
              {t?.pending.length ? " · Без ответа " + t.pending.length : ""}
            </span>
          </div>
          <button
            title="Поиск по сообщениям"
            aria-pressed={finding}
            onClick={() => {
              view("Диалог");
              searching(!finding);
              query("");
            }}
          >
            <Search />
          </button>
        </div>
        <div className="dm-tabs">
          {tabs.map((name, i) => {
            const Icon = icons[i];
            return (
              <button
                key={name}
                aria-pressed={tab === name}
                onClick={() => {
                  setSheet(undefined);
                  view(name);
                  showMenu(false);
                  follow.current = true;
                  query("");
                  searching(false);
                }}
              >
                <Icon />
                {name}
              </button>
            );
          })}
        </div>
        {t?.data.close_request && (
          <div
            className="line"
            style={{ padding: 10, flexWrap: "wrap", fontSize: 13 }}
          >
            <b>
              {t.data.close_request === "finish"
                ? "Агент предлагает завершить задачу"
                : "Агент предлагает паузу"}
            </b>
            {["keep", "approve"].map((decision) => (
              <button
                key={decision}
                disabled={
                  busy || (decision === "approve" && !!t.pending.length)
                }
                onClick={async () => {
                  wait(true);
                  revision.current++;
                  try {
                    const updated = await call<Thread>("dialog", {
                      id,
                      decision,
                      rev: t.rev,
                    });
                    revision.current++;
                    load(updated);
                    fail("");
                  } catch {
                    fail("Проверьте новые сообщения и состояние задачи.");
                  } finally {
                    wait(false);
                  }
                }}
              >
                {decision === "keep"
                  ? "Оставить открытым"
                  : t.data.close_request === "finish"
                    ? "Завершить"
                    : "На паузу"}
              </button>
            ))}
          </div>
        )}
        {offline && <p role="alert">Связь прервана. Повторяем подключение…</p>}
        {error && <p role="alert">{error}</p>}
        {!t ? (
          <div className="dm-blank">Загрузка переписки…</div>
        ) : tab === "Диалог" ? (
          <>
            {finding && (
              <div className="dm-row dm-finder">
                <Search />
                <input
                  autoFocus
                  placeholder="Поиск в последних 150 сообщениях"
                  value={find}
                  onChange={(e) => query(e.target.value)}
                />
                <span>{visible.length}</span>
                <button
                  aria-label="Закрыть поиск"
                  onClick={() => {
                    searching(false);
                    query("");
                    follow.current = true;
                  }}
                >
                  <X />
                </button>
              </div>
            )}
            <div className="dm-body">
              <div
                ref={feed}
                className="dm-chat"
                onLoad={() => {
                  if (follow.current && !find) end();
                }}
                onScroll={(e) => {
                  const f = e.currentTarget;
                  follow.current =
                    f.scrollHeight - f.clientHeight - f.scrollTop < 52;
                  pin(follow.current);
                }}
              >
                {!visible.length && (
                  <div className="dm-blank">
                    <MessagesSquare />
                    <h3>{find ? "Совпадений нет" : "Напишите агенту"}</h3>
                    <p>
                      {find
                        ? "Попробуйте другое слово."
                        : "Здесь можно уточнить задачу, запросить кадр или попросить сохранить результат."}
                    </p>
                  </div>
                )}
                {visible.map((m, i) => {
                  const mine = !!kinds[m.kind],
                    reply = messages.find((x) => x.parent === m.seq),
                    parent = messages.find((x) => x.seq === m.parent);
                  const date = day(m.created),
                    today = day(Date.now() / 1000);
                  return (
                    <div key={m.seq}>
                      {(!i || day(visible[i - 1].created) !== date) && (
                        <div className="dm-date">
                          {date === today ? "Сегодня" : date}
                        </div>
                      )}
                      <article
                        className={mine ? "dm-post outgoing" : "dm-post"}
                        id={"msg-" + m.seq}
                      >
                        {!mine && (
                          <div className="dm-bot">
                            <Bot />
                          </div>
                        )}
                        <div className="dm-bubble">
                          <div className="dm-meta">
                            <b>
                              {mine
                                ? m.kind === "message"
                                  ? "Вы"
                                  : kinds[m.kind]
                                : m.kind === "progress"
                                  ? "Прогресс"
                                  : "Агент"}
                            </b>
                            <time>{clock(m.created)}</time>
                            <button
                              title="Скопировать сообщение"
                              onClick={() =>
                                call("copy", { text: m.body, connect: false })
                                  .then(() => copy(m.seq))
                                  .catch((e) => fail(String(e)))
                              }
                            >
                              {copied === m.seq ? <Check /> : <Copy />}
                            </button>
                          </div>
                          {m.parent && (
                            <button
                              className="dm-quote"
                              disabled={!parent}
                              onClick={() => {
                                follow.current = false;
                                query("");
                                requestAnimationFrame(() =>
                                  document
                                    .getElementById("msg-" + m.parent)
                                    ?.scrollIntoView({ block: "center" }),
                                );
                              }}
                            >
                              {parent?.body ||
                                "Ответ на сообщение №" + m.parent}
                            </button>
                          )}
                          {m.kind === "image" ? (
                            image(m.body)
                          ) : (
                            <div className="dm-text">{m.body}</div>
                          )}
                          {mine && (
                            <div
                              className="dm-delivery"
                              title={
                                m.delivered
                                  ? "Доставлено за " +
                                    Math.max(
                                      0,
                                      Math.round(m.delivered - m.created),
                                    ) +
                                    " с"
                                  : ""
                              }
                            >
                              {reply ? (
                                <CheckCheck />
                              ) : m.delivered ? (
                                <Check />
                              ) : (
                                <Clock3 />
                              )}
                              {reply
                                ? "Получен ответ"
                                : m.delivered
                                  ? "Доставлено клиенту"
                                  : "В очереди"}
                            </div>
                          )}
                        </div>
                      </article>
                    </div>
                  );
                })}
              </div>
              {!bottom && !find && (
                <button className="dm-bottom" onClick={end}>
                  <ArrowDown />К последним
                </button>
              )}
            </div>
            {editable ? (
              <div className="dm-compose">
                {menu && (
                  <>
                    <button
                      className="dm-mask"
                      aria-label="Закрыть команды"
                      onClick={() => showMenu(false)}
                    />
                    <div className="dm-menu">
                      {Object.entries(kinds).map(([v, n]) => (
                        <button
                          key={v}
                          aria-pressed={v === kind}
                          onClick={() => {
                            pickKind(v);
                          }}
                        >
                          {n}
                          {v === kind && <Check />}
                        </button>
                      ))}
                    </div>
                  </>
                )}
                <div className="dm-input">
                  <textarea
                    ref={input}
                    disabled={busy}
                    maxLength={2400}
                    rows={1}
                    placeholder={
                      kind === "message"
                        ? "Написать агенту…"
                        : "Комментарий к команде…"
                    }
                    value={text}
                    onChange={(e) => change({ ...draft, text: e.target.value })}
                    onKeyDown={(e) => {
                      if (
                        (e.ctrlKey || e.metaKey) &&
                        e.key === "Enter" &&
                        !e.nativeEvent.isComposing
                      ) {
                        e.preventDefault();
                        send();
                      }
                    }}
                  />
                  <div className="dm-row">
                    <button
                      className="dm-kind"
                      disabled={busy}
                      aria-expanded={menu}
                      onClick={() => showMenu(!menu)}
                    >
                      <SlidersHorizontal />
                      {kinds[kind]}
                      <ChevronDown />
                    </button>
                    {kind === "message" ? (
                      <button
                        className="dm-fast"
                        title="Запросить превью"
                        disabled={busy}
                        onClick={() => pickKind("preview")}
                      >
                        <Images />
                        Превью
                      </button>
                    ) : (
                      <button
                        aria-label="Сбросить команду"
                        disabled={busy}
                        onClick={() => pickKind("message")}
                      >
                        <X />
                      </button>
                    )}
                    <div className="flex" />
                    <span>
                      {text.length > 2100
                        ? text.length + "/2400"
                        : "Ctrl + Enter"}
                    </span>
                    <button
                      className="dm-send"
                      title="Отправить"
                      aria-label="Отправить"
                      disabled={!body || busy}
                      onClick={send}
                    >
                      <ArrowUp />
                    </button>
                  </div>
                </div>
                <p>
                  {!connected
                    ? "Мост отключён. Сообщения останутся в очереди."
                    : kind === "pause" || kind === "stop"
                      ? "Это просьба агенту. Он увидит её при следующей проверке."
                      : "Агент получит сообщение при следующем обращении к мосту."}
                </p>
              </div>
            ) : (
              <div className="dm-row dm-closed">
                Сессия закрыта
                <button onClick={works}>
                  Мои работы <ArrowRight />
                </button>
              </div>
            )}
          </>
        ) : (
          <div key={tab + id} className="dm-scroll dm-content">
            {tab === "Критик" ? (
              <Critic
                id={id}
                draft={(value) => {
                  if (!editable || draft.text.length + value.length > 2399) {
                    fail("Диалог закрыт или текст слишком длинный");
                    return;
                  }
                  change({
                    ...draft,
                    text: [draft.text, value].filter(Boolean).join("\n"),
                    kind: "message",
                  });
                  view("Диалог");
                }}
              />
            ) : tab === "Проект" ? (
              <ProjectHub
                connected={connected}
                id={id}
                data={t.data}
                frame={sheet?.id === id ? sheet.jpeg : undefined}
                onDraft={(value) => {
                  const text = [draft.text, value].filter(Boolean).join("\n");
                  if (text.length > 2400) {
                    fail(
                      "Не помещается в черновик. Скопируйте нужную часть вручную.",
                    );
                    return;
                  }
                  change({ ...draft, text, kind: "message" });
                  view("Диалог");
                  setSheet(undefined);
                }}
              />
            ) : tab === "Диагностика" ? (
              <Diagnostics task={t} />
            ) : tab === "Файлы" ? (
              <ProjectFiles task={id} value={t.data.files || []} />
            ) : tab === "Превью" ? (
              <>
                <FrameReview
                  analyze={(jpeg) => {
                    setSheet({ id, jpeg });
                    view("Проект");
                  }}
                />
                <div className="shots">
                  {!messages.some((m) => m.kind === "image") && (
                    <p>
                      Запросите превью в диалоге или выберите кадры из
                      обменника.
                    </p>
                  )}
                  {messages
                    .filter((m) => m.kind === "image")
                    .reverse()
                    .map((m) => (
                      <figure key={m.seq}>
                        {image(m.body)}
                        <figcaption>{clock(m.created)}</figcaption>
                      </figure>
                    ))}
                </div>
              </>
            ) : (
              <>
                <div className="dm-progress">
                  <h3>Проверено</h3>
                  <p>{t.data.verified || "Пока нет отметок"}</p>
                  <h3>Далее</h3>
                  <p>{t.data.next || "—"}</p>
                  {t.data.plan?.length ? (
                    <>
                      <h3>
                        План ·{" "}
                        {t.data.plan.filter((x) => x.state === "done").length}{" "}
                        из {t.data.plan.length}
                      </h3>
                      {t.data.plan.map((x, i) => (
                        <p key={i}>
                          <b>
                            {
                              {
                                done: "✓ Готово",
                                doing: "В работе",
                                blocked: "Пауза",
                                todo: "Далее",
                              }[x.state]
                            }
                          </b>{" "}
                          · {x.text}
                        </p>
                      ))}
                    </>
                  ) : null}
                  {t.data.requirements?.length ? (
                    <>
                      <h3>Требования</h3>
                      {t.data.requirements.map((x, i) => (
                        <p key={i}>{String(x)}</p>
                      ))}
                    </>
                  ) : null}
                </div>
                <div className="timeline">
                  {t.timeline?.map((r) => (
                    <article key={r.rev}>
                      <time>
                        Версия {r.rev} ·{" "}
                        {new Date(r.ts / 1e6).toLocaleString("ru")}
                      </time>
                      <h3>{r.verified || "Начало работы"}</h3>
                      <p>{r.next}</p>
                    </article>
                  ))}
                </div>
              </>
            )}
          </div>
        )}
      </div>
      {zoom && (
        <button
          className="dm-zoom"
          aria-label="Закрыть изображение"
          onClick={() => expand("")}
        >
          <X />
          <Preview name={zoom} />
        </button>
      )}
    </div>
  );
  function pickKind(v: string) {
    showMenu(false);
    change({ ...draft, kind: v });
    input.current?.focus();
  }
}

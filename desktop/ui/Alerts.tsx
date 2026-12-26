import { useEffect, useState } from "react";
import { Bell, Volume2 } from "lucide-react";
import { call } from "./api";
import type { useTasks } from "./Desk";

export type Feed = {
  error: string;
  muted: number;
  runs: { task: string; seconds: number; busy: boolean; warning: string }[];
  events: {
    id: number;
    kind: string;
    task: string;
    title: string;
    at: number;
    hint: string;
  }[];
};
type Props = {
  model: ReturnType<typeof useTasks>;
  feed?: Feed;
  open: (task: string) => void;
};
export function Alerts({ model, feed, open }: Props) {
  const { alerts, toggle, options, change, tasks } = model;
  const [msg, set] = useState("");
  const [signals, list] = useState<Record<string, string>>({});
  const [prompt, type] = useState(""),
    [working, wait] = useState(false),
    [selected, select] = useState(""),
    [note, report] = useState("");
  const [keyState, shared] = useState(""),
    [key, enter] = useState("");
  const words = prompt.trim().split(/\s+/).filter(Boolean).length;
  async function refresh(q: object = {}) {
    try {
      const data = await call("signals", q);
      list(data.items || {});
      wait(!!data.busy);
      if (data.created) select(data.created);
      report(data.error || "");
    } catch (e) {
      report(String(e));
      wait(false);
    }
  }
  useEffect(() => {
    void refresh();
    call<string>("nyx_status")
      .then(shared)
      .catch(() => {});
  }, []);
  useEffect(() => {
    if (working) {
      const t = setTimeout(() => void refresh(), 1300);
      return () => clearTimeout(t);
    }
  }, [working, signals]);
  const latest = feed?.events || [];
  async function act(action: string) {
    try {
      await call(action, { mute: !feed?.muted });
      set(
        action === "alarm_test"
          ? "Проверьте всплывающее окно" + (options.audio ? " и звук." : ".")
          : "",
      );
    } catch (e) {
      set(String(e));
    }
  }
  return (
    <section className="card alert-options">
      <div className="line">
        <Bell />
        <h3>Уведомления агента</h3>
        <div className="flex" />
        <button aria-pressed={alerts} onClick={() => toggle(!alerts)}>
          {alerts ? "Включены" : "Выключены"}
        </button>
      </div>
      <p>
        Studio следит за задачами с историей, даже когда окно свёрнуто в трей.
        Сообщит об ответе, завершении, препятствии или потере связи.
      </p>
      <div className="line">
        <label>
          Предупредить после
          <select
            value={options.minutes}
            onChange={(e) =>
              change({ ...options, minutes: Number(e.target.value) })
            }
          >
            {[3, 5, 8, 15, 30].map((m) => (
              <option key={m} value={m}>
                {m} мин
              </option>
            ))}
          </select>{" "}
          без запросов
        </label>
      </div>
      <p>
        Агент может писать код без обращений к мосту. Если редактор выполняет
        запрос, напомним через {Math.max(30, options.minutes * 2)} мин.
      </p>
      <div className="line">
        <label>
          <input
            type="checkbox"
            checked={options.audio}
            onChange={(e) => change({ ...options, audio: e.target.checked })}
          />{" "}
          Звук
        </label>
        <label>
          <input
            type="checkbox"
            checked={options.updates}
            onChange={(e) => change({ ...options, updates: e.target.checked })}
          />{" "}
          Прогресс и превью
        </label>
      </div>
      <div className="line">
        <button onClick={() => act("alarm_test")}>
          <Volume2 />
          Проверить сигнал
        </button>
        {alerts && (
          <button onClick={() => act("alarm_mute")}>
            {feed?.muted ? "Возобновить" : "Тишина на 30 минут"}
          </button>
        )}
      </div>
      <label className="line">
        Громкость · {options.volume}%
        <input
          style={{ width: "55%", accentColor: "var(--accent)" }}
          type="range"
          min={0}
          max={100}
          value={options.volume}
          onChange={(e) => change({ ...options, volume: +e.target.value })}
        />
      </label>
      <details className="tone-panel designer">
        <summary>Создать сигнал с Haiku 5.5</summary>
        <p>
          {keyState === "saved"
            ? "Общий ключ сохранён в Windows."
            : keyState === "session"
              ? "Общий ключ активен до выхода."
              : "Подключите общий ключ Nyxos."}{" "}
          В Nyxos отправляется только описание. Каждый запрос оплачивается
          отдельно. Studio синтезирует короткий сигнал локально.
        </p>
        {keyState !== "saved" && (
          <div className="line">
            {keyState !== "session" && (
              <input
                type="password"
                autoComplete="off"
                placeholder="Ключ Nyxos"
                value={key}
                onChange={(e) => enter(e.target.value)}
              />
            )}
            <button
              onClick={async () => {
                try {
                  await call("nyx_save", {
                    key: key.trim() || (await call("nyx_read")),
                  });
                  shared("saved");
                  enter("");
                } catch (e) {
                  report(String(e));
                }
              }}
            >
              Запомнить в Windows
            </button>
          </div>
        )}
        <div className="line">
          <input
            className="signal-description"
            autoComplete="off"
            value={prompt}
            maxLength={80}
            onChange={(e) => type(e.target.value)}
            placeholder="Два коротких мягких щелчка"
          />
          <span>{words} / 6 слов</span>
          <button
            className="primary"
            disabled={
              working ||
              words < 1 ||
              words > 6 ||
              !["session", "saved"].includes(keyState)
            }
            onClick={() => {
              wait(true);
              void refresh({ prompt });
            }}
          >
            {working ? "Создаю…" : "Создать"}
          </button>
        </div>
        {note && <p role="status">{note}</p>}
        {Object.keys(signals).length > 0 && (
          <div className="line">
            <select
              aria-label="Мои сигналы"
              value={selected}
              onChange={(e) => select(e.target.value)}
            >
              <option value="">Мои сигналы</option>
              {Object.entries(signals).map(([v, n]) => (
                <option key={v} value={v}>
                  {n}
                </option>
              ))}
            </select>
            <button
              disabled={!selected}
              onClick={() =>
                call("tone_preview", { tone: selected }).catch((e) =>
                  report(String(e)),
                )
              }
            >
              <Volume2 />
              Послушать
            </button>
            <button
              disabled={
                !selected ||
                working ||
                Object.values(options.tones).includes(selected)
              }
              title="Для удаления сначала снимите назначение"
              onClick={() => {
                void refresh({ remove: selected });
                select("");
              }}
            >
              Удалить
            </button>
          </div>
        )}
        <p>Новые сигналы доступны в списке каждого события ниже.</p>
      </details>
      <details className="tone-panel">
        <summary>Звуки по событиям · {6 + Object.keys(signals).length}</summary>
        <p>
          Кнопка с динамиком проигрывает пример даже при выключенных
          уведомлениях.
        </p>
        {Object.entries({
          quiet: ["Нет запросов · " + options.minutes + " мин", "echo"],
          lost: ["Мост отключился", "drop"],
          back: ["Агент вернулся", "dew"],
          done: ["Задача завершена", "rise"],
          blocked: ["Агенту нужна помощь", "pulse"],
          reply: ["Ответ в диалоге", "glass"],
          long: ["Долгая операция", "pulse"],
          image: ["Новое превью", "dew"],
          progress: ["Прогресс", "glass"],
        }).map(([id, [label, fallback]]) => {
          const tone = options.tones[id] || fallback;
          return (
            <div key={id} className="tone-row">
              <span>{label}</span>
              <select
                aria-label={label}
                value={tone}
                onChange={(e) =>
                  change({
                    ...options,
                    tones: { ...options.tones, [id]: e.target.value },
                  })
                }
              >
                {Object.entries({
                  echo: "Эхо",
                  glass: "Стекло",
                  rise: "Взлёт",
                  drop: "Спуск",
                  pulse: "Пульс",
                  dew: "Капля",
                  ...signals,
                  off: "Без звука",
                }).map(([v, n]) => (
                  <option key={v} value={v}>
                    {n}
                  </option>
                ))}
              </select>
              <button
                disabled={tone === "off"}
                aria-label={"Послушать · " + label}
                onClick={() =>
                  call("tone_preview", { tone }).catch((e) => set(String(e)))
                }
              >
                <Volume2 />
              </button>
            </div>
          );
        })}
        <button onClick={() => change({ ...options, tones: {} })}>
          Вернуть стандартные звуки
        </button>
      </details>
      <p role="status">{feed?.error || model.alarmError || msg}</p>
      {latest.length > 0 && (
        <details>
          <summary>Последние уведомления · {latest.length}</summary>
          {latest.map((e) => (
            <div key={e.id} className="line">
              <time>{new Date(e.at * 1000).toLocaleTimeString("ru")}</time>
              <span>{e.title}</span>
              {e.task && (
                <button onClick={() => open(e.task)}>
                  {tasks
                    .find((t) => t.project === e.task)
                    ?.title?.slice(0, 40) || "Диалог"}
                </button>
              )}
            </div>
          ))}
        </details>
      )}
    </section>
  );
}
export function AgentStatus({
  feed,
  open,
  settings,
}: {
  feed?: Feed;
  open: (task: string) => void;
  settings: () => void;
}) {
  const [seen, mark] = useState(0);
  if (!feed) return null;
  const recent = feed.events[0];
  return (
    <>
      {feed.runs.map((r) => (
        <div
          key={r.task}
          className={"agent-line " + (r.warning ? "attention" : "")}
        >
          <span>
            {r.warning === "long"
              ? "Долгая операция"
              : r.warning
                ? "Агент давно не на связи"
                : r.busy
                  ? "Редактор выполняет запрос"
                  : "Последний запрос"}{" "}
            ·{" "}
            {r.seconds < 60
              ? "меньше минуты"
              : Math.floor(r.seconds / 60) + " мин"}
            {r.busy ? "" : " назад"}
          </span>
          <button onClick={() => open(r.task)}>Диалог</button>
        </div>
      ))}
      {recent &&
        recent.id > seen &&
        !["quiet", "long", "test", "progress", "image"].includes(
          recent.kind,
        ) && (
          <div className="agent-line">
            <b>{recent.title}</b>
            {recent.task && (
              <button onClick={() => open(recent.task)}>Открыть</button>
            )}
            <button onClick={() => mark(recent.id)}>Скрыть</button>
          </div>
        )}
      {(!!feed.muted || feed.error) && (
        <div className="agent-line">
          <span>
            {feed.error || "Тишина ещё " + Math.ceil(feed.muted / 60) + " мин"}
          </span>
          <button onClick={settings}>Настройки</button>
        </div>
      )}
    </>
  );
}

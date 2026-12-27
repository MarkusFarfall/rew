import { ModelSwitch } from "../../src/ModelSwitch";
import { models, type Model } from "../../src/nyx";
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
  const [durations, listDurations] = useState<Record<string, number>>({});
  const [prompt, type] = useState(""),
    [duration, setDuration] = useState("1.0"),
    [working, wait] = useState(false),
    [note, report] = useState("");
  const [keyState, shared] = useState(""),
    [key, enter] = useState("");
  const [soundModel, selectModel] = useState<Model>(() => {
    try {
      const id = localStorage.getItem("studio.signal.model");
      if (id === "claude-haiku-5-5" || id === "glm-5.3-flash" || id === "gpt-6-luna") return id;
    } catch { /* storage may be unavailable */ }
    return "glm-5.4";
  });
  const words = prompt.trim().split(/\s+/).filter(Boolean).length;
  const parsedDuration = Number(duration.replace(",", "."));
  const validDuration =
    Number.isFinite(parsedDuration) &&
    parsedDuration >= 0.1 &&
    parsedDuration <= 4.0;
  async function refresh(q: object = {}) {
    try {
      const data = await call("signals", q);
      list(data.items || {});
      listDurations(data.durations || {});
      wait(!!data.busy);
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
        <summary>Создать сигнал · {models[soundModel].title}</summary>
        <div className="model-field">
          Модель генератора
          <ModelSwitch label="Модель генератора" value={soundModel} disabled={working}
            onChange={id => {
              selectModel(id);
              try { localStorage.setItem("studio.signal.model", id); } catch { /* session only */ }
            }} />
        </div>
        <p>
          {keyState === "saved"
            ? "Общий ключ сохранён в Windows."
            : keyState === "session"
              ? "Общий ключ активен до выхода."
              : "Подключите общий ключ Nyxos."}{" "}
          В Nyxos отправляются описание и длительность сигнала. Каждый запрос оплачивается
          отдельно. Studio синтезирует короткий сигнал локально.{" "}
          При 300 токенах на входе и 500 на выходе ≈ {"$" + ((models[soundModel].input * 300 + models[soundModel].output * 500) / 1e6).toFixed(5)}.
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
          <label className="line" style={{ gap: 6, margin: 0 }}>
            <span>Длительность</span>
            <input
              aria-label="Длительность сигнала в секундах"
              type="number"
              min={0.1}
              max={4}
              step={0.1}
              value={duration}
              onChange={(e) => setDuration(e.target.value)}
              style={{ width: 72 }}
            />
            <span>с (0.1–4.0)</span>
          </label>
          <button
            className="primary"
            disabled={
              working ||
              words < 1 ||
              words > 6 ||
              !validDuration ||
              !["session", "saved"].includes(keyState)
            }
            onClick={() => {
              wait(true);
              void refresh({ prompt, duration: parsedDuration, model: soundModel });
            }}
          >
            {working ? "Создаю…" : "Создать"}
          </button>
        </div>
        {!validDuration && duration.trim() !== "" && (
          <p role="status">Укажите длительность от 0.1 до 4.0 сек.</p>
        )}
        {note && <p role="status">{note}</p>}
        {Object.keys(signals).length > 0 && (
          <div style={{ display: "grid", gap: 6 }}>
            {Object.entries(signals).map(([id, name]) => (
              <div key={id} className="tone-row">
                <span>
                  {name}
                  {durations[id]
                    ? ` · ${(durations[id] / 1000).toFixed(durations[id] % 100 === 0 ? 1 : 2)} с`
                    : ""}
                </span>
                <button
                  aria-label={"Послушать · " + name}
                  onClick={() =>
                    call("tone_preview", { tone: id }).catch((e) =>
                      report(String(e)),
                    )
                  }
                >
                  <Volume2 />
                  Послушать
                </button>
                <button
                  disabled={working}
                  aria-label={"Удалить · " + name}
                  onClick={() => {
                    const nextTones = Object.fromEntries(
                      Object.entries(options.tones).filter(([, v]) => v !== id),
                    );
                    if (
                      Object.keys(nextTones).length !==
                      Object.keys(options.tones).length
                    ) {
                      change({ ...options, tones: nextTones });
                    }
                    void refresh({ remove: id });
                  }}
                >
                  Удалить
                </button>
              </div>
            ))}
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
  compact,
  feed,
  open,
  settings,
}: {
  feed?: Feed;
  open: (task: string) => void;
  compact?: boolean;
  settings: () => void;
}) {
  const [seen, mark] = useState(0);
  if (!feed) return null;
  const recent = feed.events[0];
  return (
    <>
      {feed.runs.filter(r=>!compact || r.warning).map((r) => (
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

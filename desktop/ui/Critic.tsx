import { useEffect, useState } from "react";
import { call } from "./api";
type Pref = {
  mode: string;
  level: string;
  role: string;
  rounds: number;
  wait: number;
  budget: number;
  images: boolean;
  technical: boolean;
  requirements: boolean;
};
type Data = {
  prefs: Pref;
  spent: number;
  items: {
    rev: number;
    stage: string;
    round: number;
    state: string;
    answer: string;
    cost: number;
  }[];
};
const labels: Record<string, string> = {
  pending: "В очереди",
  running: "Проверяю…",
  pass: "Принято",
  fix: "Есть замечания",
  unknown: "Нужна проверка",
  error: "Ошибка",
  skip: "Пропущено",
};
export function Critic({
  id,
  draft,
}: {
  id: string;
  draft: (s: string) => void;
}) {
  const [state, set] = useState<Data>(),
    [p, edit] = useState<Pref>(),
    [note, say] = useState(""),
    [busy, wait] = useState(false);
  useEffect(() => {
    let alive = true;
    async function read() {
      try {
        const d = await call<Data>("critic", { id });
        if (alive) {
          set(d);
          edit((old) => old || d.prefs);
        }
      } catch (e) {
        if (alive) say(String(e));
      }
    }
    read();
    const t = setInterval(read, 3000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [id]);
  if (!p || !state) return <p>{note || "Загрузка…"}</p>;
  const dirty = Object.keys(p).some(
    (k) => p[k as keyof Pref] !== state.prefs[k as keyof Pref],
  );
  async function save(manual = false) {
    wait(true);
    try {
      const d = await call<Data>(
        "critic",
        manual ? { id, manual } : { id, prefs: p },
      );
      set(d);
      edit(d.prefs);
      say(
        manual
          ? "Проверка по текущей версии. Повторно за ту же версию не списываем."
          : "Сохранено",
      );
    } catch (e) {
      say(String(e));
    } finally {
      wait(false);
    }
  }
  return (
    <div className="hub">
      <section className="hub-card">
        <h3>Критик · Haiku 5.5</h3>
        <p>
          Агент сохраняет этап, получает замечания и перепроверяет результат.
          Таймаут не закрывает диалог.
        </p>
        <div className="hub-row">
          <select
            aria-label="Режим критика"
            value={p.mode}
            onChange={(e) => edit({ ...p, mode: e.target.value })}
          >
            {Object.entries({
              off: "Выключен",
              manual: "Вручную",
              major: "Крупные этапы",
              all: "Каждая отметка",
              final: "Только финал",
            }).map(([v, t]) => (
              <option key={v} value={v}>
                {t}
              </option>
            ))}
          </select>
          <button
            className="primary"
            disabled={!dirty || busy}
            onClick={() => save()}
          >
            Сохранить
          </button>
          <button
            disabled={busy || dirty || p.mode === "off"}
            onClick={() => save(true)}
          >
            Проверить сейчас
          </button>
        </div>
        {note && <p role="status">{note}</p>}
        <small>
          Nyxos получит текст задачи, отчёт, приоритеты, последние сообщения и
          выбранные данные. Используется сохранённый ключ из «Проект → Haiku».
          Ручная оценка доступна здесь. Автоматическую клиент 11.2 получает при
          отметке этапа.
        </small>
        <div className="hub-row">
          <label>
            Роль
            <select
              value={p.role}
              onChange={(e) => edit({ ...p, role: e.target.value })}
            >
              {[
                "Авто",
                "Арт-директор",
                "Реализм",
                "Анимация",
                "Техническая проверка",
                "Геймдизайн",
                "Приёмка",
              ].map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
          <label>
            Уровень
            <select
              value={p.level}
              onChange={(e) => edit({ ...p, level: e.target.value })}
            >
              {["Мягкий", "Обычный", "Строгий"].map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
          <label>
            Раундов на этап
            <select
              value={p.rounds}
              onChange={(e) => edit({ ...p, rounds: +e.target.value })}
            >
              {[1, 2, 3, 4, 5].map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
          <label>
            Ожидание, с
            <select
              value={p.wait}
              onChange={(e) => edit({ ...p, wait: +e.target.value })}
            >
              {[15, 20, 30, 45, 60].map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
        </div>
        <div className="hub-row">
          {(["requirements", "technical", "images"] as const).map((k, i) => (
            <label key={k}>
              <input
                type="checkbox"
                checked={p[k]}
                onChange={(e) => edit({ ...p, [k]: e.target.checked })}
              />
              {["Требования", "Диагностика", "Кадры агента из renders"][i]}
            </label>
          ))}
        </div>
        <small>
          Кадры выбирает агент из общего обменника. При включении до четырёх
          изображений отправляются автоматически.
        </small>
        <label>
          Бюджет критика, ${" "}
          <input
            type="number"
            step=".01"
            min={0}
            max={10}
            value={p.budget / 1e6}
            onChange={(e) =>
              edit({ ...p, budget: Math.round(+e.target.value * 1e6) })
            }
          />{" "}
          · с резервом ${(state.spent / 1e6).toFixed(6)}
        </label>
      </section>
      {state.items.map((x) => (
        <section className="hub-card" key={x.rev}>
          <strong>
            {labels[x.state]} · {x.stage}
          </strong>
          <small>
            Версия {x.rev} · раунд {x.round} · ${(x.cost / 1e6).toFixed(6)}
          </small>
          <p>{x.answer}</p>
          {x.answer && (
            <button
              onClick={() =>
                draft(
                  "Перепроверь замечания критика по версии " +
                    x.rev +
                    " и исправь подтверждённые дефекты.\n" +
                    x.answer,
                )
              }
            >
              В черновик агенту
            </button>
          )}
        </section>
      ))}
    </div>
  );
}

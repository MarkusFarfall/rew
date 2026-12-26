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
  auto_send: boolean;
  on_image: boolean;
};
type Item = {
  id: number;
  rev: number;
  stage: string;
  round: number;
  state: string;
  answer: string;
  cost: number;
  frames?: string[];
  sent?: boolean;
};
type Data = {
  prefs: Pref;
  spent: number;
  items: Item[];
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
const leaf = (p: string) => p.split("/").pop() || p;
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
      say(manual ? "Проверка запущена." : "Сохранено");
    } catch (e) {
      say(String(e));
    } finally {
      wait(false);
    }
  }
  async function sendDirect(itemId: number) {
    wait(true);
    try {
      const d = await call<Data>("critic", { id, send_id: itemId });
      set(d);
      say("Замечание отправлено напрямую в диалог агенту.");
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
          Смотрит фото/рендеры результата и сам отправляет замечания агенту.
        </p>
        <div className="hub-row" style={{ flexWrap: "wrap", gap: 8 }}>
          <select
            aria-label="Режим критика"
            value={p.mode}
            onChange={(e) => edit({ ...p, mode: e.target.value })}
          >
            {Object.entries({
              off: "Выключен",
              manual: "Вручную",
              major: "Авто (этапы и фото)",
              all: "Каждая отметка",
              final: "Только финал",
            }).map(([v, t]) => (
              <option key={v} value={v}>
                {t}
              </option>
            ))}
          </select>
          <select
            aria-label="Уровень строгости"
            value={p.level}
            onChange={(e) => edit({ ...p, level: e.target.value })}
          >
            {["Мягкий", "Обычный", "Строгий"].map((x) => (
              <option key={x}>{x}</option>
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
        <div className="hub-row" style={{ flexWrap: "wrap", gap: "8px 16px" }}>
          <label>
            <input
              type="checkbox"
              checked={!!p.images}
              onChange={(e) => edit({ ...p, images: e.target.checked })}
            />
            Смотреть фото и рендеры
          </label>
          <label>
            <input
              type="checkbox"
              checked={!!p.auto_send}
              onChange={(e) => edit({ ...p, auto_send: e.target.checked })}
            />
            Сам отправляет замечания агенту
          </label>
        </div>
        {note && <p role="status">{note}</p>}
        <details style={{ marginTop: 6 }}>
          <summary style={{ cursor: "pointer", fontSize: 13 }}>
            Расширенные настройки
          </summary>
          <div
            className="hub-row"
            style={{ flexWrap: "wrap", gap: "8px 14px", marginTop: 8 }}
          >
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
          <div
            className="hub-row"
            style={{ flexWrap: "wrap", gap: "8px 14px", marginTop: 6 }}
          >
            <label>
              <input
                type="checkbox"
                checked={!!p.on_image}
                onChange={(e) => edit({ ...p, on_image: e.target.checked })}
              />
              Проверять новые превью агента
            </label>
            <label>
              <input
                type="checkbox"
                checked={!!p.requirements}
                onChange={(e) => edit({ ...p, requirements: e.target.checked })}
              />
              Требования
            </label>
            <label>
              <input
                type="checkbox"
                checked={!!p.technical}
                onChange={(e) => edit({ ...p, technical: e.target.checked })}
              />
              Диагностика
            </label>
          </div>
          <label style={{ display: "block", marginTop: 6 }}>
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
          <small style={{ display: "block", marginTop: 6 }}>
            Используется общий ключ Nyxos из «Проект → Haiku». Критик сам
            подбирает кадры: review_frames → превью из диалога → свежие файлы
            renders/ → референс пользователя. Если фото нет, попросит агента
            прислать скриншот вместо оценки вслепую.
          </small>
        </details>
      </section>
      {state.items.map((x) => (
        <section className="hub-card" key={x.id ?? x.rev}>
          <strong>
            {labels[x.state] || x.state} · {x.stage}
          </strong>
          <small>
            Версия {x.rev} · раунд {x.round} · ${(x.cost / 1e6).toFixed(6)}
            {x.sent ? " · Отправлено агенту" : ""}
          </small>
          <small>
            {x.frames && x.frames.length > 0
              ? `По фото (${x.frames.length}): ${x.frames.map(leaf).join(", ")}`
              : "Без фото (только текст)"}
          </small>
          <p>{x.answer}</p>
          {x.answer && (
            <div className="hub-row">
              <button
                className={x.sent ? undefined : "primary"}
                disabled={busy}
                onClick={() => sendDirect(x.id)}
              >
                {x.sent ? "Отправить повторно" : "Отправить агенту"}
              </button>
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
                В черновик
              </button>
            </div>
          )}
        </section>
      ))}
    </div>
  );
}

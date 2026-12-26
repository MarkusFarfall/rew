import { useState, useRef, useEffect } from "react";
import {
  Copy,
  ChevronDown,
  Sparkles,
  ArrowUpRight,
  Paperclip,
  Eye,
  Layers3,
  X,
} from "lucide-react";
import {
  initial,
  makeId,
  route,
  specification,
  brief,
  Settings,
  Spec,
  TaskSource,
} from "./tasks";
import "./new-task.css";
import { usePlanner } from "./Planner";
import { sensitive } from "./nyx";
import routes from "./routes.json";

const examples = [
  [
    "Самолёт и сцена",
    "Создай реалистичную модель самолёта на свой выбор и красивую сцену с ним в Blender. Сделай так, чтобы потом можно было снять с ним фильм.",
  ],
  [
    "Интерфейс и ворона",
    "В Unity поправь интерфейс, добавь эффекты, оживи ворону, сейчас она статичное изображение. Придумай логику и анимацию клика по ней.",
  ],
  [
    "Игра с нуля",
    "Сделай в Unity небольшую 2D игру про курьера с препятствиями, прогрессом и перезапуском уровня.",
  ],
  [
    "Фильм",
    "Сними в Blender фильм про этот самолёт. Покажи взлёт, полёт над горами и посадку. Сохрани исходную модель.",
  ],
];
type Props = {
  source?: TaskSource;
  unlink?: () => void;
  connected: boolean;
  canRemember: boolean;
  desktop?: boolean;
  vault?: (action: string, fields?: object) => Promise<string>;
  en?: boolean;
  manual: () => void;
  submit: (text: string, id: string, spec: Spec) => Promise<void>;
  connection?: string;
  setConnection?: (v: string) => void;
  archive: () => void;
  listFiles?: () => Promise<string[]>;
};
const labels: Record<string, string> = {
  blender: "Blender",
  unity: "Unity",
  both: "Оба",
  auto: "Авто",
  edit: "Доработка",
  create: "С нуля",
  audit: "Только анализ",
};
export default function NewTask(p: Props) {
  const [task, write] = useState(""),
    [o, set] = useState<Settings>(initial),
    [show, view] = useState(false),
    [busy, wait] = useState(false),
    [msg, notify] = useState(""),
    [files, load] = useState<string[]>([]),
    [refs, attach] = useState<string[]>([]),
    [browse, open] = useState(false);
  const [id, change] = useState(makeId);
  const textarea = useRef<HTMLTextAreaElement>(null);
  const spec = specification(
    task,
    { ...o, history: o.history && p.canRemember },
    p.source,
    refs,
  );
  const ai = usePlanner(spec, p.vault);
  const h = ai.hints;
  if (h) spec.hints = h;
  const plan = h
      ? {
          engine: h.editor,
          mode: h.mode,
          candidates: routes.filter((r) =>
            r.skills.some((k) => h.skills.includes(k)),
          ),
        }
      : route(task, o),
    audit = o.mode === "audit";
  const signature = JSON.stringify(spec);
  useEffect(() => {
    change(makeId());
    notify("");
  }, [signature]);
  function toggle(k: keyof Settings, v: unknown) {
    set((prev) => ({ ...prev, [k]: v }));
  }
  function buttons(
    k: keyof Settings,
    name: string,
    opts: Record<string, string>,
  ) {
    return (
      <div className="nt-row">
        <b>{name}</b>
        <div>
          {Object.entries(opts).map(([v, n]) => (
            <button
              key={v}
              aria-pressed={o[k] === v}
              onClick={() => toggle(k, v)}
            >
              {n}
            </button>
          ))}
        </div>
      </div>
    );
  }
  function flag(k: keyof Settings, title: string, disabled = false) {
    return (
      <label>
        <input
          type="checkbox"
          checked={!disabled && !!o[k]}
          disabled={disabled}
          onChange={(e) => toggle(k, e.target.checked)}
        />
        {title}
      </label>
    );
  }
  async function send() {
    if (!task.trim() || ai.pending) return;
    if (ai.containsKey || sensitive(task))
      return notify("Уберите ключи из задания.");
    if (
      p.connection?.trim() &&
      !/^(?:MCP-CONNECT\s+)?https?:\/\/[^\s#]+#[\w-]{16,}$/.test(
        p.connection.trim(),
      )
    ) {
      notify("Проверьте строку MCP-CONNECT целиком, включая ключ.");
      return;
    }
    if (
      /MCP-CONNECT\s+https?:|BRIDGE_TOKEN\s*=|https?:\/\/[^\s]+#[\w-]{16,}|\{\{BRIDGE_CONNECT\}\}/i.test(
        task,
      )
    ) {
      notify(
        "Уберите ключ из описания. Используйте отдельную строку подключения.",
      );
      return;
    }
    wait(true);
    try {
      await p.submit(
        brief(
          spec,
          id,
          p.connected
            ? p.desktop
              ? "{{BRIDGE_CONNECT}}"
              : p.connection || ""
            : "",
          p.en,
        ),
        id,
        spec,
      );
      notify(
        "Скопировано. Вставьте в новый чат и приложите ZIP агента." +
          (spec.history ? " ID " + id : ""),
      );
    } catch (e) {
      notify(String(e));
    } finally {
      wait(false);
    }
  }
  async function filesMenu() {
    open(!browse);
    if (!browse && p.listFiles)
      try {
        load(await p.listFiles());
      } catch (e) {
        notify(String(e));
      }
  }
  return (
    <div className="newtask">
      <div className="nt-top">
        <span>
          <Sparkles />{" "}
          {p.source ? "Следующая задача" : "Один запрос · одна сессия"}
        </span>
        <button onClick={p.manual}>
          <Layers3 />
          Ручные профили
          <ArrowUpRight />
        </button>
      </div>
      <h2>{p.source ? "Что сделать с результатом?" : "Что нужно сделать?"}</h2>
      <p>Опишите результат своими словами. Можно объединить несколько задач.</p>
      {p.source && (
        <div className="nt-origin">
          <span>
            Исходник · {p.source.title} · версия {p.source.rev}
          </span>
          <button onClick={p.unlink} title="Отвязать исходник">
            <X />
          </button>
        </div>
      )}
      <div className="nt-entry">
        <textarea
          ref={textarea}
          aria-label="Задача"
          maxLength={7000}
          value={task}
          onChange={(e) => write(e.target.value)}
          placeholder={
            p.source
              ? examples[3][1]
              : "Например, создай самолёт и поставь его на аэродром на закате…"
          }
        />
        <div className="nt-tools">
          {p.listFiles && (
            <button onClick={filesMenu}>
              <Paperclip />
              Файлы {refs.length || ""}
            </button>
          )}
          {examples.slice(p.source ? 3 : 0, p.source ? 4 : 3).map(([n, t]) => (
            <button
              key={n}
              disabled={!!task.trim()}
              onClick={() => {
                write(t);
                textarea.current?.focus();
              }}
            >
              {n}
            </button>
          ))}
          {task && (
            <button
              className="nt-clear"
              title="Очистить задачу"
              onClick={() => write("")}
            >
              <X />
            </button>
          )}
        </div>
      </div>
      {browse && (
        <div className="nt-files">
          {files.length
            ? files.map((f) => (
                <label key={f}>
                  <input
                    type="checkbox"
                    checked={refs.includes(f)}
                    onChange={() =>
                      attach(
                        refs.includes(f)
                          ? refs.filter((x) => x !== f)
                          : [...refs, f],
                      )
                    }
                  />
                  {f}
                </label>
              ))
            : "Добавьте референсы в разделе «Файлы»."}
        </div>
      )}
      {ai.panel}
      {task.trim() && !ai.pending && (
        <div className="nt-route">
          <div>
            <strong>{h ? "Подбор Nyxos" : "Предварительный подбор"}</strong>
            <span>
              {labels[plan.engine]} · {labels[plan.mode]}
            </span>
          </div>
          <div>
            {plan.candidates.map((c) => (
              <span key={c.title} title={c.skills.join(", ")}>
                {c.title}
              </span>
            ))}
          </div>
          <p>
            Агент уточнит выбор по открытой сцене.{" "}
            {plan.candidates.length
              ? "Наведите на направление, чтобы увидеть справочники."
              : ""}
          </p>
        </div>
      )}
      <div className="nt-card">
        {buttons("engine", "Редакторы", {
          auto: "Авто",
          blender: "Blender",
          unity: "Unity",
          both: "Оба",
        })}
        {buttons("quality", "Проработка", {
          quick: "Быстро",
          standard: "Обычно",
          maximum: "Максимум",
        })}
        <div className="nt-flags">
          {flag("save", "Сохранить результат", audit)}
          {flag("history", "Запомнить задачу", audit || !p.canRemember)}
        </div>
        <p>
          {audit
            ? "Только осмотр. Правки и запись отключены."
            : !p.canRemember
              ? "История доступна при подключении к Bridge 8, 9 или 10."
              : spec.history
                ? p.desktop
                  ? "Задание появится в «Моих работах». В разделе «Диалог» можно писать агенту с клиентом 10."
                  : "Агент создаст запись в Bridge 8, 9 или 10 при запуске задачи."
                : "Без записи в «Мои работы». Лента вызовов Studio остаётся в памяти."}
        </p>
        <details>
          <summary>
            Дополнительные настройки <ChevronDown />
          </summary>
          {buttons("mode", "Режим", {
            auto: "Авто",
            create: "С нуля",
            edit: "Доработать",
            audit: "Анализ",
          })}
          {buttons("freedom", "Самостоятельность", {
            strict: "По заданию",
            balanced: "Баланс",
            creative: "Творчески",
          })}
          <div className="nt-flags">
            {flag("backup", "Резервная копия", !spec.save)}
            {flag("web", "Поиск референсов в сети")}
            {flag("paid", "Разрешить платные сервисы", audit)}
          </div>
        </details>
      </div>
      {!p.desktop && (
        <input
          className="nt-connect"
          type="password"
          autoComplete="off"
          placeholder="MCP-CONNECT · вставьте подключение"
          aria-label="Подключение"
          value={p.connection}
          onChange={(e) => p.setConnection?.(e.target.value)}
        />
      )}
      <div className="nt-actions">
        <button disabled={busy || !task.trim() || ai.pending} onClick={send}>
          <Copy />
          {p.connected ? "Скопировать задание" : "Копировать без подключения"}
        </button>
        <button disabled={ai.pending} onClick={() => view(!show)}>
          <Eye />
          {show ? "Скрыть" : "Просмотр"}
        </button>
        <button onClick={p.archive}>
          ZIP агента <ArrowUpRight />
        </button>
      </div>
      <p role="status">
        {msg ||
          (!p.connected
            ? "Для работы с редактором подключите мост перед копированием."
            : "Передавайте подключение только доверенному агенту.")}
      </p>
      {show && !ai.pending && !ai.containsKey && !sensitive(task) && (
        <pre>{brief(spec, id, "•••", p.en)}</pre>
      )}
    </div>
  );
}

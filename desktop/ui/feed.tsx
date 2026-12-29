import { useEffect, useState } from "react";
import { call, stamp } from "./api";
import { Pause, Play, Trash2, ChevronRight, X, Copy } from "lucide-react";
type Entry = {
  uid: string;
  editor: string;
  tool: string;
  action: string;
  at: number;
  status: string;
  ms?: number;
  http?: number;
  code?: string;
  response?: string;
  arguments?: string;
};
const labels: Record<string, string> = {
  running: "В работе",
  returned: "Ответ",
  failed: "Ошибка",
  unknown: "Проверить",
};
export default function Feed({ external }: { external: boolean }) {
  const [rows, set] = useState<Entry[]>([]),
    [paused, pause] = useState(false),
    [filter, search] = useState(""),
    [editor, choose] = useState(""),
    [id, open] = useState(""),
    [detail, show] = useState<Entry>(),
    [copied, mark] = useState("");
  useEffect(() => {
    let alive = true,
      t = 0;
    async function poll() {
      try {
        if (!document.hidden && !external) {
          if (!paused) {
            const data = await call<Entry[]>("trace");
            if (alive) set(data);
          }
          if (id) {
            const data = await call<Entry>("trace", { uid: id });
            if (alive) show(data);
          }
        }
      } finally {
        if (alive) t = window.setTimeout(poll, 1000);
      }
    }
    poll();
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape") open("");
    };
    window.addEventListener("keydown", esc);
    return () => {
      alive = false;
      clearTimeout(t);
      window.removeEventListener("keydown", esc);
    };
  }, [paused, external, id]);
  if (external)
    return (
      <div className="notice">
        Чтобы видеть запросы, закройте внешний мост и запустите мост из Bridge
        Studio.
      </div>
    );
  const filtered = rows.filter(
    (r) =>
      (!editor ||
        (editor === "failed" && r.status === "failed") ||
        r.editor === editor) &&
      [r.tool, r.action].join(" ").toLowerCase().includes(filter.toLowerCase()),
  );
  return (
    <div style={{ marginBottom: 28 }}>
      <div className="line">
        <h2>Действия агента{rows.length?" · "+filtered.length:""}</h2>
        <div className="flex" />
        <button onClick={() => pause(!paused)}>
          {paused ? <Play /> : <Pause />}
          {paused ? "Продолжить" : "Пауза ленты"}
        </button>
        <button
          disabled={!rows.length}
          title="Очистить локальную ленту"
          onClick={async () => {
            await call("trace", { clear: true });
            set([]);
          }}
        >
          <Trash2 />
          Очистить
        </button>
      </div>
      <p style={{ marginTop: 8, fontSize: 13 }}>
        Последние 150 вызовов редакторов хранятся в памяти до выхода из Studio.
        Пауза останавливает только обновление списка.
        {editor==="babylon" && <><br/>Журнал подключения и времени вызовов без содержимого запросов сохраняется в Workspace/logs/babylon.jsonl.</>}
      </p>
      <div className="chips">
        {["Все", "Blender", "Unity", "Babylon.js", "Ошибки"].map((n, i) => {
          const k = ["", "blender", "unity", "babylon", "failed"][i];
          return (
            <button
              key={k}
              className={editor === k ? "chosen" : ""}
              onClick={() => choose(k)}
            >
              {n}
            </button>
          );
        })}
        <input
          className="flex"
          aria-label="Поиск по инструменту или действию" placeholder="Инструмент или действие"
          value={filter}
          onChange={(e) => search(e.target.value)}
        />
      </div>
      <div
        className="card list"
        style={{ maxHeight: "48vh", overflow: "auto" }}
      >
        {!filtered.length ? (
          <div className="empty">
            {rows.length
              ? <>Нет совпадений <button onClick={()=>{search("");choose("")}}>Сбросить фильтры</button></>
              : "Здесь появятся вызовы редакторов. Нажмите на вызов, чтобы посмотреть код и ответ."}
          </div>
        ) : (
          filtered.map((r) => (
            <button
              key={r.uid}
              onClick={() => {
                show(r);
                mark("");
                open(r.uid);
              }}
            >
              <time>{stamp(r.at / 1000)}</time>
              <strong
                style={{
                  color: r.editor === "babylon" ? "#59dcbc" : r.editor === "unity" ? "#879eff" : "#ed944d",
                  textTransform: "capitalize",
                }}
              >
                {r.editor}
              </strong>
              <b>
                {r.tool}
                {r.action && " · " + r.action}
              </b>
              <span>{r.ms != null ? r.ms + " мс" : "…"}</span>
              <em
                style={{
                  color:
                    r.status === "failed"
                      ? "#f37683"
                      : r.status === "returned"
                        ? "var(--green)"
                        : undefined,
                }}
              >
                {labels[r.status]}
              </em>
              <ChevronRight />
            </button>
          ))
        )}
      </div>
      {id && detail && (
        <div className="backdrop" onMouseDown={() => open("")}>
          <div
            className="modal"
            role="dialog"
            onMouseDown={(e) => e.stopPropagation()}
          >
            <div className="line">
              <h2>
                {detail.uid
                  ? detail.editor + " · " + detail.tool
                  : "Запись уже удалена"}
              </h2>
              <div className="flex" />
              <button autoFocus onClick={() => open("")}>
                <X />
              </button>
            </div>
            {detail.uid && (
              <>
                <p>
                  {stamp(detail.at / 1000)} · {labels[detail.status]}{" "}
                  {detail.http ? " · HTTP " + detail.http : ""}{" "}
                  {detail.ms != null ? " · " + detail.ms + " мс" : ""}
                </p>
                {[
                  ["Код", detail.code],
                  ["Аргументы", detail.arguments],
                  ["Ответ редактора", detail.response],
                ].map(
                  ([label, body]) =>
                    body && (
                      <div key={label} style={{ marginTop: 18 }}>
                        <div className="line">
                          <strong>{label}</strong>
                          <div className="flex" />
                          <button
                            onClick={() =>
                              call("copy", { text: body, connect: false }).then(
                                () => mark(label!),
                              )
                            }
                          >
                            <Copy />
                            {copied === label ? "Скопировано" : "Копировать"}
                          </button>
                        </div>
                        <pre>{body}</pre>
                      </div>
                    ),
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

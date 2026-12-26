import { useState, useEffect } from "react";
import { ArrowDownToLine, RefreshCw, HardDrive } from "lucide-react";
import { OutputSettings } from "./OutputSettings";
import { call, Status } from "./api";

type Release = {
  state: string;
  current: string;
  portable: boolean;
  version?: string;
  size?: number;
  notes?: string;
  checked?: number;
  received?: number;
  attempt?: number;
  error?: string;
};
const size = (n: number) =>
  n >= 1073741824
    ? (n / 1073741824).toFixed(1) + " ГиБ"
    : (n / 1048576).toFixed(1) + " МиБ";

export function Updates({
  running,
  settings,
}: {
  running: boolean;
  settings: boolean;
}) {
  const [info, set] = useState<Release>(),
    [error, fail] = useState(""),
    [later, snooze] = useState(""),
    [requested, request] = useState(false),
    [installing, wait] = useState(false),
    [confirm, ask] = useState(false);
  async function check(mode = "") {
    try {
      if (mode === "download") request(true);
      const r = await call<Release>("updates", { mode });
      if (r?.state) {
        set(r);
        fail("");
      }
    } catch (e) {
      fail(String(e));
    }
  }
  useEffect(() => {
    void check("check");
    const id = setInterval(
      () => {
        if (!document.hidden) void check("check");
      },
      6 * 3600 * 1000,
    );
    return () => clearInterval(id);
  }, []);
  useEffect(() => {
    if (info?.state !== "checking" && info?.state !== "downloading") return;
    const t = setTimeout(() => void check(), 700);
    return () => clearTimeout(t);
  }, [info]);
  const status = info?.state,
    available = status === "available",
    ready = status === "ready",
    downloading = status === "downloading";
  if (
    !settings &&
    (!(available || ready || downloading || (requested && status === "error")) || (later && later === info?.version))
  )
    return null;
  const title = ready
    ? "Обновление проверено"
    : downloading
      ? "Загрузка обновления"
      : available
        ? "Доступна Studio " + info?.version
        : "Обновления Studio";
  return (
    <section className="studio-update card">
      <div className="line">
        <strong>{title}</strong>
        <span>
          {info?.portable ? "Portable" : "Setup"} · {info?.current || "4.4.0"}
          {ready || downloading ? " → " + info?.version : ""}
        </span>
        <div className="flex" />
        {(settings || status === "error") && !ready && !downloading && (
          <button
            disabled={status === "checking"}
            onClick={() => {
              snooze("");
              void check("check");
            }}
          >
            <RefreshCw className={status === "checking" ? "spin" : ""} />
            {status === "checking" ? "Проверяю…" : "Проверить обновления"}
          </button>
        )}
        {available && (
          <button className="primary" onClick={() => void check("download")}>
            <ArrowDownToLine />
            Скачать · {size(info?.size || 0)}
          </button>
        )}
        {ready && !confirm && (
          <button
            disabled={running}
            className="primary"
            onClick={() => ask(true)}
          >
            Установить обновление
          </button>
        )}
        {!settings && !downloading && !installing && (
          <button
            onClick={() => {
              request(false);
              snooze(info?.version || "");
              ask(false);
            }}
          >
            Позже
          </button>
        )}
      </div>
      {status === "current" && (
        <p>
          Установлена актуальная версия. Проверено в{" "}
          {new Date((info?.checked || 0) * 1000).toLocaleTimeString("ru")}.
        </p>
      )}
      {status === "error" && <>
        <p role="alert">{info?.error}</p>
        <div className="line">
          <button onClick={()=>call("release_page").catch(e=>fail(String(e)))}>Открыть загрузки в браузере</button>
          <button onClick={()=>call("copy",{text:[info?.current,info?.portable?"Portable":"Setup",info?.error].join(" · "),connect:false}).catch(e=>fail(String(e)))}>Скопировать ошибку</button>
        </div>
        {info?.portable && <p>Для ручного обновления закройте Studio через трей. Распакуйте Portable в новую папку. До запуска скопируйте туда рядом с EXE прежний workspace.path, если он есть, иначе папку Workspace. Сохраните старую версию до проверки истории.</p>}
      </>}
      {downloading && (info?.attempt||1)>1 && <p>Повторная загрузка · попытка {info?.attempt} из 3</p>}
      {info?.notes && <p>{info.notes}</p>}
      {downloading && <progress value={info?.received || 0} max={info?.size} />}
      {ready && running && (
        <p>Завершите работу с агентом и остановите мост перед установкой.</p>
      )}
      {ready && confirm && !running && (
        <>
          <p>
            Studio сохранит копию Workspace и закроется.{" "}
            {info?.portable
              ? "Откроется новая переносная версия. Обновите старый ярлык, чтобы он запускал новую копию."
              : "Откроется установщик Windows."}
          </p>
          <div className="line">
            <button disabled={installing} onClick={() => ask(false)}>
              Отмена
            </button>
            <button
              className="primary"
              disabled={installing}
              onClick={async () => {
                wait(true);
                try {
                  await call("upgrade");
                } catch (e) {
                  await check();
                  fail(String(e));
                  wait(false);
                  ask(false);
                }
              }}
            >
              {installing ? "Подготовка копии…" : "Закрыть и установить"}
            </button>
          </div>
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}

type Plan = {
  parent: string;
  target: string;
  size: number;
  free: number;
  files: number;
};
export function Storage({ s }: { s: Status }) {
  const [free, space] = useState<number>(),
    [plan, set] = useState<Plan>(),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  useEffect(() => {
    call("storage")
      .then((r) => space(r.free))
      .catch(() => {});
  }, []);
  async function act(commit = false) {
    fail("");
    wait(true);
    try {
      if (commit) {
        await call("relocate", {
          parent: plan?.parent,
          reset: !!s.storageError,
        });
        return;
      }
      const parent = await call<string | null>("pick_storage");
      if (parent) set({ ...(await call<Omit<Plan, "parent">>("storage_plan", { parent })), parent });
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  return (
    <div className="disk-setup">
      <OutputSettings legacy={!!s.legacy}/>
      <h3>Рабочая папка Studio</h3>
      <p>{s.path}</p>
      <p>
        {free != null ? "Свободно " + size(free) + ". " : ""}История, обменник и
        журналы хранятся в Workspace. Кеш uv и временные файлы моста — рядом.
      </p>
      {s.active || s.legacy ? (
        <p>Для смены папки остановите мост.</p>
      ) : s.storageError ? (
        <button disabled={busy} onClick={() => act(true)}>
          Вернуться к исходной папке и перезапустить
        </button>
      ) : (
        <>
          <button disabled={busy} onClick={() => act()}>
            <HardDrive />
            Выбрать другой диск или папку
          </button>
          {plan && (
            <div className="notice">
              <div>
                <b>
                  {plan.files} файлов · {size(plan.size)} · свободно{" "}
                  {size(plan.free)}
                </b>
                <p>{plan.target}</p>
                <p>
                  Studio скопирует данные, проверит их и перезапустится. Старую
                  папку можно удалить вручную после проверки. Внешние проекты редакторов останутся на своих местах.
                </p>
                <div className="line">
                  <button disabled={busy} onClick={() => set(undefined)}>
                    Отмена
                  </button>
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={() => act(true)}
                  >
                    {busy ? "Копирование…" : "Перенести и перезапустить"}
                  </button>
                </div>
              </div>
            </div>
          )}
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </div>
  );
}

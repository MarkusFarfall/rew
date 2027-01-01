import { useState, useEffect } from "react";
import { ArrowDownToLine, RefreshCw, HardDrive, Undo2 } from "lucide-react";
import { OutputSettings } from "./OutputSettings";
import { call, Status } from "./api";

type Release = {
  state: string;
  current: string;
  rollback?: string;
  home?:string;
  workspace?:string;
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
    [revert, chooseRevert] = useState(false),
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
  if (status==="preview") return <section><h3>Web Preview</h3><p>Тестовая сборка с отдельными данными. Автообновление из основного канала отключено.</p></section>;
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
          {info?.portable ? "Portable" : "Setup"} · {info?.current || "7.4.1"}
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
        {ready && !confirm && !revert && (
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
      {(settings || confirm) && info?.home && <div style={{overflowWrap:"anywhere",userSelect:"text"}}>
        <p>Папка программы · <code>{info.home}</code></p>
        <p>Рабочие данные · <code>{info.workspace}</code></p>
      </div>}
      {status === "current" && (
        <p>
          Установлена актуальная версия. Проверено в{" "}
          {new Date((info?.checked || 0) * 1000).toLocaleTimeString("ru")}.
        </p>
      )}
      {status === "error" && <>
        <p role="alert">{info?.error}</p>
        {/TLS|12175|12037|12038|12045/.test(info?.error || "") &&
          <p>Проверьте дату и время Windows. Откройте загрузки в браузере. Если браузер тоже предупреждает о сертификате, не обходите предупреждение. Попробуйте другую сеть.</p>}
        <div className="line">
          <button onClick={()=>call("release_page").catch(e=>fail(String(e)))}>Открыть загрузки в браузере</button>
          <button onClick={()=>call("copy",{text:[info?.current,info?.portable?"Portable":"Setup",info?.error].join(" · "),connect:false}).catch(e=>fail(String(e)))}>Скопировать ошибку</button>
        </div>
        {info?.portable && <p>Для ручного обновления закройте Studio через трей. Сохраните копию Workspace и workspace.path, затем замените файлы программы в текущей папке.</p>}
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
            Studio обновит резервную копию истории в StudioHistory рядом с Workspace и перезапустится.{" "}
            {info?.portable
              ? "Studio заменит файлы программы в текущей папке. Рабочие данные и ярлык останутся на месте."
              : "Установщик заменит программу в указанной выше папке. Расположение рабочих данных сохранится."}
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
      {settings && info?.rollback && !confirm && (
        <div style={{borderTop:"1px solid var(--line, #394651)",paddingTop:14,marginTop:12}}>
          <div className="line">
            <strong>Возврат к Studio {info.rollback}</strong>
            <span>Без интернета</span>
            <div className="flex" />
            {!revert && <button disabled={running || downloading || installing}
              onClick={()=>{fail("");chooseRevert(true)}}>
              <Undo2/>Вернуться к {info.rollback}
            </button>}
          </div>
          {running ? <p>Для отката завершите работу с агентом и остановите мост кнопкой питания.</p> :
           downloading ? <p>Дождитесь завершения загрузки.</p> :
           <p>Проекты, история и настройки останутся на месте. В {info.rollback} нет раздела Web-проектов. Его файлы сохранятся.</p>}
          {revert && !running && !downloading && <>
            <p>Studio проверит запуск {info.rollback}, сохранит текущую программу и копию базы в StudioCache, затем перезапустится. Для возврата на новую версию проверьте обновления.</p>
            <div className="line">
              <button disabled={installing} onClick={()=>chooseRevert(false)}>Отмена</button>
              <button disabled={installing} className="primary" onClick={async()=>{
                wait(true);fail("");
                try { await call("upgrade",{rollback:info.rollback,confirm:true}) }
                catch(e){fail(String(e));wait(false)}
              }}>{installing ? "Проверяю и сохраняю копию…" : "Закрыть и откатить"}</button>
            </div>
          </>}
        </div>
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
      <HistoryRecovery s={s}/>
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

type HistoryFolder = {path:string; count:number; modified:number; title:string; backup:boolean};
export function HistoryRecovery({s,empty=false}:{s:Status;empty?:boolean}){
  const [results,setResults]=useState<HistoryFolder[]>()
  const [selected,select]=useState<HistoryFolder>()
  const [busy,wait]=useState(false)
  const [error,fail]=useState("")
  async function search(manual=false){
    wait(true)
    fail("")
    select(undefined)
    try{
      const parent=manual?await call<string|null>("pick_search"):undefined
      if(manual && !parent)return
      const found=await call<HistoryFolder[]>("find_history",{parent})
      setResults(found)
    }catch(err){fail(String(err))}
    finally{wait(false)}
  }
  async function reopen(){
    if(!selected)return
    wait(true)
    fail("")
    try{await call("relocate",{reopen:selected.path})}
    catch(err){fail(String(err));wait(false)}
  }
  if(s.legacy)return <p className="notice">Показана история внешнего моста. Для доступа к локальным работам закройте внешний мост и перезапустите Studio.</p>
  return <div className="history-recovery" data-empty={empty}>
    <div className="line">
      <div className="history-path"><strong>{empty?"Не видите прежние работы?":"Рабочая папка"}</strong>
      <code>{s.storageError?"Сохранённая папка недоступна":s.path}</code></div>
      <button disabled={busy} onClick={()=>search()}>{busy?"Подождите…":"Найти прежние работы"}</button>
    </div>
    {results && <>
      <div className="line">
        <p>{results.length?"Выберите папку по пути, дате и последней задаче.":"Других журналов здесь нет. Выберите старую папку Studio, Workspace или папку с её резервной копией."}</p>
        <button disabled={busy} onClick={()=>search(true)}>Указать папку</button>
        <button disabled={busy} onClick={()=>{setResults(undefined);select(undefined);fail("")}}>Скрыть</button>
      </div>
      <div className="history-choices">
      {results.map(item=><button key={item.path} disabled={busy} aria-pressed={selected===item} onClick={()=>select(item)}>
        <strong>{item.backup?"Резервная копия · ":""}Работ {item.count} · {new Date(item.modified).toLocaleString("ru")}</strong>
        <code>{item.path}</code><span>{item.title}</span>
      </button>)}
      </div>
      {selected && <>
        <p>{selected.backup?"Studio создаст отдельную копию. Резервная копия истории может содержать только записи и переписку.":"Studio откроет выбранную папку на месте. Не удаляйте её после переключения."} Текущие работы останутся в прежней папке. Открывайте только свои данные.</p>
        {s.active?<p>Для переключения остановите мост кнопкой питания.</p>:
          <button className="primary" disabled={busy} onClick={reopen}>Открыть и перезапустить Studio</button>}
      </>}
    </>}
    {error&&<p role="alert">{error}</p>}
  </div>
}

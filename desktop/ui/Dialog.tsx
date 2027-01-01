import {preferences} from "./preferences";
import {DialoguePlanner} from "./DialoguePlanner";
import { Continuity, type ContinuityReport } from "./Continuity";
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
  ChevronLeft,
  ChevronRight,
  Clock3,
  Copy,
  FolderOpen,
  Images,
  ListChecks,
  MessageCircle,
  MessagesSquare,
  PanelLeft,
  Paperclip,
  Plus,
  Search,
  SlidersHorizontal,
  UploadCloud,
  File as FileIcon,
  X,
} from "lucide-react";
import { useLayoutEffect } from "react";
import { activityLabels, type Feed } from "./Alerts";
import { ProjectFiles, Recovery } from "./ProjectFiles";
import { Attachments } from "./Attachments";
import { useEffect, useState, useRef } from "react";
import { FrameReview } from "./FrameReview";
import { call, folders } from "./api";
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
type Binding = {backend:string;port:number;target:string};
type Thread = {
  bindings?: Binding[];
  changes?: {calls:number; images:number; files:{path:string;bytes:number}[]; jobs:{id:string;tool:string;status:string}[]};
  continuity?: ContinuityReport;
  critic?: {open:number;disputed:number;busy:boolean;disputes?:{id:number;text:string;reason:string}[]} | null;
  coverage?:{expected:number;described:number;missing:number};
  renders?:{id:string;state:string;total:number;done:number;camera:string;age:number}[];
  rev: number;
  id: string;
  data: {
    spec?:import("../../src/tasks").Spec;
    close_request?: string;
    continued_after_finish?: boolean;
    finish_reason?:string;
    late_images?: number;
    last_image_at?: number;
    state: string;
    verified: string;
    next: string;
    files?: string[];
    requirements?: string[];
    outcome_report?: {id:string;target:string;state:string;evidence:string}[];
    plan?: { text: string; evidence?:string; state: "done" | "doing" | "blocked" | "todo" }[];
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
  activityWindows?: {at:number; tools:Record<string,number>; files:string[]; failed:number}[];
  timeline?: {
    rev: number;
    ts: number;
    spec?:import("../../src/tasks").Spec;
    close_request?: string;
    continued_after_finish?: boolean;
    finish_reason?:string;
    late_images?: number;
    last_image_at?: number;
    state: string;
    verified: string;
    next: string;
  }[];
  messages: Message[];
  pending: number[];
};
function EditorBinding({id,backend,current}:{id:string;backend:string;current?:Binding}) {
  const [port,setPort]=useState(String(current?.port || (backend==="unity"?8080:8000)));
  const [target,setTarget]=useState(current?.target || "");
  const [note,say]=useState(""),[busy,wait]=useState(false);
  async function apply(remove=false){
    wait(true);
    try {
      await call("dialog",{id,binding:{backend,port:remove?0:Number(port),target:remove?"":target}});
      say(remove?"Порт освобождён":"Привязка сохранена. Переподключите клиент агента.");
    } catch(e) {say(String(e))} finally {wait(false)}
  }
  return <div className="binding-row">
    <label>{backend==="unity"?"Unity":"Blender"} · порт MCP
      <input type="number" min="1024" max="65535" value={port} onChange={e=>setPort(e.target.value)}/>
    </label>
    <label>{backend==="unity"?"Папка проекта":"Открытый .blend"} · по желанию
      <input value={target} placeholder="Без проверки пути" onChange={e=>setTarget(e.target.value)}/>
    </label>
    <button disabled={busy || !Number(port)} onClick={()=>apply()}>Закрепить</button>
    {current && <button disabled={busy} onClick={()=>apply(true)}>Освободить</button>}
    {note && <small role="status">{note}</small>}
  </div>
}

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
      {task.changes && <details className="hub-card">
        <summary>После отметки · файлов {task.changes.files.length} · изображений {task.changes.images} · заданий {task.changes.jobs.length}</summary>
        <p>Обнаружены на диске. Перед повтором проверьте результат в редакторе.</p>
        {task.changes.jobs.map(j=><p key={j.id}>{j.tool} · {j.id} · {jobLabel[j.status] || j.status}</p>)}
        {task.changes.files.map(f=><p style={{overflowWrap:"anywhere"}} key={f.path}>{f.path} · {Math.ceil(f.bytes/1024)} КБ</p>)}
      </details>}
      {task.bindings && task.data.state!=="done" && <details className="hub-card">
        <summary>Закрепить редактор за задачей · {task.bindings.length || "общий доступ"}</summary>
        <p>Укажите порт запущенного локального HTTP MCP. Другие задачи потеряют доступ к этому порту. Дополнительный порт должен принимать запросы без ключа моста. При проверке пути доступны вызовы кода и базовое чтение. Смена файла потребует обновить путь.</p>
        {["blender","unity"].map(backend=><EditorBinding key={task.id+backend} id={task.id} backend={backend} current={task.bindings?.find(b=>b.backend===backend)}/>)}
      </details>}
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
const isImage = (n: string) => /\.(png|jpe?g|webp|gif|bmp)$/i.test(n);
const splitPath = (p: string) => {
  const i = p.lastIndexOf("/");
  return i >= 0
    ? { group: p.slice(0, i), name: p.slice(i + 1) }
    : { group: "", name: p };
};
const leafName = (p: string) => splitPath(p).name;
const shortFile = (f: string) =>
  f.replace(/^([a-f\d]{9})[a-f\d]{40,}([a-f\d]{5}\.)/i, "$1…$2");
const FILE_TAG = /\n?\[Файлы обменника:\s*([^\]]+)\]\s*$/;
function parseBody(raw: string): { text: string; files: string[] } {
  const m = raw.match(FILE_TAG);
  if (!m) return { text: raw, files: [] };
  const files = m[1]
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  return { text: raw.slice(0, m.index).trim(), files };
}
function Preview({ name, thumb }: { name: string; thumb?: boolean }) {
  const [src, set] = useState<string|null>(null);
  useEffect(() => {
    let alive = true;
    const { group, name: file } = splitPath(name);
    call("preview", { name: file, group, thumb })
      .then((x) => alive && set(x.image || ""))
      .catch(() => alive && set(""));
    return () => {
      alive = false;
    };
  }, [name, thumb]);
  return src ? (
    <img
      style={
        thumb
          ? undefined
          : { display: "block", maxWidth: "100%", maxHeight: 280 }
      }
      src={src}
      alt={name}
    />
  ) : thumb ? null : <span role="status">{src===null ? "Загрузка…" : "Нет превью"}</span>;
}
function PictureViewer({name,pictures,select}:{name:string; pictures:string[];select:(v:string)=>void}) {
  const box=useRef<HTMLDialogElement>(null);
  useEffect(()=>{
    const dialog=box.current!;
    dialog.showModal();
    return ()=>dialog.close();
  },[]);
  const i=pictures.indexOf(name);
  function step(n:number){select(pictures[(i+n+pictures.length)%pictures.length])}
  return <dialog ref={box} className="dm-viewer" aria-label="Изображения диалога"
    onCancel={()=>select("")} onClick={e=>{if(e.target===box.current) select("")}}
    onKeyDown={e=>{if(e.key==="ArrowLeft")step(-1); if(e.key==="ArrowRight")step(1)}}>
    <div className="line">
      <b title={name}>{leafName(name)}</b>
      <span aria-live="polite">{i+1} / {pictures.length}</span>
      {pictures.length>1 && <>
        <button aria-label="Предыдущий кадр" onClick={()=>step(-1)}><ChevronLeft/></button>
        <button aria-label="Следующий кадр" onClick={()=>step(1)}><ChevronRight/></button>
      </>}
      <button title="Закрыть · Esc" aria-label="Закрыть изображение" onClick={()=>select("")}><X/></button>
    </div>
    <div className="dm-picture" onClick={e=>{if(e.target===e.currentTarget)select("")}}><Preview key={name} name={name}/></div>
  </dialog>
}
type Row = {
  project: string;
  title: string;
  state: string;
  ts: number;
  rev: number;
};
type Draft = { text: string; kind: string; files: string[] };
const drafts = new Map<string, Draft>();
const titles: Record<string, string> = {
  active: "В работе",
  prepared: "Ожидает агента",
  done: "Завершено",
  blocked: "На паузе",
};
import { ProjectHub } from "./ProjectHub";
import type { CriticTarget } from "./CriticDefaults";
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
  criticSettings,
  initialTab="Диалог",
  start,
  focus,
  onSelect,
  seen,
  unread,
  monitor,
  connected,
  works,
}: {
  criticSettings: (target:CriticTarget)=>void;
  initialTab?: string;
  start: () => void;
  focus: string;
  onSelect: (id: string) => void;
  seen: (id: string, n: number) => void;
  unread: string[];
  monitor?: Feed;
  connected: boolean;
  works: () => void;
}) {
  const [details,showDetails]=useState(false)
  const [enterSend,sendOnEnter]=useState(()=>preferences.getItem("studio.enterSend")==="yes")
  const [list, set] = useState<Row[]>(),
    [id, select] = useState(focus),
    [thread, load] = useState<Thread>(),
    [search, filter] = useState(""),
    [sheet, setSheet] = useState<{ id: string; jpeg: string }>(),
    [tab, view] = useState(initialTab),
    [error, fail] = useState(""),
    [menu, showMenu] = useState(false),
    [busy, wait] = useState(false),
    [offline, readError] = useState(false),
    [rail, toggle] = useState(false),
    [find, query] = useState(""),
    [finding, searching] = useState(false),
    [bottom, pin] = useState(true),
    [copied, copy] = useState(0),
    [zoom, expand] = useState(""),
    [dragging, setDragging] = useState(false),
    [uploading, setUploading] = useState(false),
    [draft, update] = useState<Draft>(
      drafts.get(focus) || { text: "", kind: "message", files: [] },
    );
  const { text, kind, files } = draft;
  const draftRef = useRef(draft);
  draftRef.current = draft;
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
  const [planner,openPlanner]=useState("");
  const editable = t && ["active", "prepared"].includes(t.data.state);
  const fileSuffix = files.length
    ? (text.trim() ? "\n" : "") + "[Файлы обменника: " + files.join(", ") + "]"
    : "";
  const body =
    text.trim() + fileSuffix ||
    (["message", "change", "urgent"].includes(kind) ? "" : kinds[kind]);
  const rows =
    list?.filter((x) =>
      (x.title + " " + x.project).toLowerCase().includes(search.toLowerCase()),
    ) || [];
  function change(v: Draft) {
    draftRef.current = v;
    update(v);
    drafts.set(id, v);
  }
  function addFiles(next: string[]) {
    if (!next.length) return;
    const cur = draftRef.current;
    change({ ...cur, files: [...new Set([...cur.files, ...next])] });
  }
  function removeFile(target: string) {
    const cur = draftRef.current;
    change({ ...cur, files: cur.files.filter((f) => f !== target) });
  }
  async function attachPaths(paths: string[]) {
    if (!paths.length || !editable || uploading || busy) return;
    setUploading(true);
    fail("");
    try {
      const imported = await call<string[]>("import", {
        group: "references",
        paths,
        unique: true,
        sync: true,
      });
      addFiles(imported || []);
    } catch (e) {
      fail(String(e));
    } finally {
      setUploading(false);
    }
  }
  async function onPaste(e: React.ClipboardEvent<HTMLTextAreaElement>) {
    const items = Array.from(e.clipboardData?.items || []);
    const imgItem = items.find((item) => item.type.startsWith("image/"));
    if (!imgItem || !editable || uploading || busy) return;
    const blob = imgItem.getAsFile();
    if (!blob) return;
    e.preventDefault();
    setUploading(true);
    fail("");
    try {
      const dataUrl = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || ""));
        reader.onerror = () => reject(new Error("Не удалось прочитать буфер"));
        reader.readAsDataURL(blob);
      });
      const ext =
        imgItem.type === "image/jpeg"
          ? ".jpg"
          : imgItem.type === "image/webp"
            ? ".webp"
            : imgItem.type === "image/gif"
              ? ".gif"
              : ".png";
      const saved = await call<string>("import_bytes", {
        group: "references",
        name: "clipboard" + ext,
        data: dataUrl,
      });
      if (saved) addFiles([saved]);
    } catch (err) {
      fail(String(err));
    } finally {
      setUploading(false);
    }
  }
  function choose(key: string) {
    if (busy||uploading) return;
    revision.current++;
    select(key);
    onSelect(key);
    view("Диалог");
    const nextDraft = drafts.get(key) || {
      text: "",
      kind: "message",
      files: [],
    };
    draftRef.current = nextDraft;
    update(nextDraft);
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
        if (id && !all.some((x) => x.project === id)) {
          const fallback =
            (all.find((x) => x.state === "active") || all[0])?.project || "";
          if (busy||uploading) return;
          choose(fallback);
          load(undefined);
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
  }, [id,busy,uploading]);
  useEffect(() => {
    if (tab !== "Диалог" || !editable || !window.__TAURI__?.event) return;
    const listeners = ["enter", "leave", "drop"].map((ev) =>
      window.__TAURI__.event.listen("tauri://drag-" + ev, ({ payload }) => {
        if (document.querySelector("dialog[open]")) return;
        if (ev === "enter") setDragging(true);
        else if (ev === "leave") setDragging(false);
        else if (ev === "drop") {
          setDragging(false);
          if (payload?.paths?.length) void attachPaths(payload.paths);
        }
      }),
    );
    return () => {
      setDragging(false);
      listeners.forEach((p) => p.then((off) => off()));
    };
  }, [tab, editable, id, uploading,busy]);
  useEffect(() => {
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        if (zoom) expand("");
        else if (menu) showMenu(false);
        else if (finding) {
          searching(false);
          query("");
        } else if(rail) toggle(false);
        else if(details) showDetails(false);
      }
    };
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [zoom, menu, finding, rail, details]);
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
    if (!body || busy || uploading || !editable) return;
    if (body.length > 2400)
      return fail(
        "Сообщение вместе со списком файлов превышает 2400 символов. Уберите часть текста или вложений.",
      );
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
      change({ text: "", kind: "message", files: [] });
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
      <button key={name} className="dm-thumb" onClick={() => expand(name)}>
        <Preview name={name} thumb />
        <span>{shortFile(leafName(name))}</span>
      </button>
    );
  }
  function renderFiles(paths: string[]) {
    if (!paths.length) return null;
    const imgs = paths.filter(isImage);
    const others = paths.filter((p) => !isImage(p));
    return (
      <div className="dm-msg-files">
        {imgs.map((p) => image(p))}
        {others.map((p) => {
          const { group, name } = splitPath(p);
          return (
            <button
              key={p}
              className="dm-file-pill"
              title={"Открыть папку · " + p}
              onClick={() =>
                call("open", { group }).catch((e) => fail(String(e)))
              }
            >
              <FileIcon />
              <span>{shortFile(name)}</span>
              {group && <small>{folders[group] || group}</small>}
            </button>
          );
        })}
      </div>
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
                  disabled={busy||uploading}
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
        {dragging && tab === "Диалог" && editable && (
          <div className="dm-drop-overlay">
            <UploadCloud />
            <span>Отпустите файлы, чтобы прикрепить к сообщению</span>
          </div>
        )}
        <div className="dm-row dm-title">
          <button
            aria-label="Список задач"
            title="Список задач"
            aria-expanded={rail}
            onClick={() => toggle(!rail)}
          >
            <PanelLeft /> Задачи
          </button>
          <div className="dm-subject">
            <h2 title={selected?.title}>{selected?.title || id}</h2>
            <span>
              <i data-state={run?.warning ? "blocked" : selected?.state} />
              {t?.data.close_request ? "Ждёт вашего решения" : activityLabels[run?.activity || ""] ? activityLabels[run?.activity || ""] : run?.warning
                ? "Долгая пауза"
                : run?.busy
                  ? "Редактор выполняет запрос"
                  : run
                    ? "Активность · " +
                      (run.seconds < 60
                        ? "только что"
                        : Math.floor(run.seconds / 60) + " мин назад")
                    : selected?.state === "active"
                      ? "Сессия открыта"
                      : titles[selected?.state || ""]}
              {t?.pending.length ? " · Без ответа " + t.pending.length : ""}
            </span>
          </div>
          {tab!=="Диалог"?<button className="dm-return" onClick={()=>{view("Диалог");showDetails(false);follow.current=true}}><MessageCircle/>К переписке</button>:
            <button className="dm-details" aria-expanded={details||!!t?.data.close_request} aria-label="Сведения о задаче" onClick={()=>t?.data.close_request?view("Этапы"):showDetails(!details)}>
              <ListChecks/>Сведения
              {!!t?.critic&&(t.critic.busy||t.critic.open+t.critic.disputed>0)&&<span className="cr-badge" title="Замечания критика">{t.critic.busy?"…":t.critic.open+t.critic.disputed}</span>}
              <ChevronDown/>
            </button>}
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
        <div className="dm-context" hidden={tab==="Диалог"&&!details&&!t?.data.close_request}>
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
                {name==="Критик" && t?.critic && <span className="cr-badge">{t.critic.busy?"…":t.critic.open+t.critic.disputed}</span>}
              </button>
            );
          })}
        </div>
        {t?.critic && (tab==="Диалог" || (t.data.close_request && tab!=="Критик")) && (t.critic.open+t.critic.disputed>0 || t.critic.busy) && (
          <button className="cr-notice" onClick={()=>view("Критик")}>
            <Bot/>Критик {t.critic.busy && "· идёт проверка"} {t.critic.open>0 && "· открыто "+t.critic.open} {t.critic.disputed>0 && "· спорно "+t.critic.disputed} <ArrowRight/>
          </button>
        )}
        {t && tab==="Диалог" && <div className="studio-facts">
          {t.changes?.jobs.filter(j=>["accepted","running"].includes(j.status)).slice(0,2).map(j=>
            <div key={j.id} className="studio-render"><b>{j.tool}</b><span>{jobLabel[j.status]} · {j.id}</span></div>)}
          {t.renders?.filter(job=>job.age<(job.state==="done"?15:job.state==="error"?120:720)).slice(0,2).map(job=>
            <div key={job.id} className="studio-render" title={job.id}>
              <b>Blender · {({queued:"Запуск",running:"Рендер",done:"Готово",error:"Ошибка",stale:"Нет новых кадров"} as Record<string,string>)[job.state]}</b>
              <progress max={job.total} value={job.done} aria-label="Кадры этой задачи"/>
              <span>{job.done}/{job.total} {job.camera}</span>
            </div>)}
          {t.critic?.disputes?.map(r=><details key={r.id}>
            <summary>Возражение агента · #{r.id} · {r.text.slice(0,64)}</summary>
            <p>{r.text}</p><p><b>Аргументы агента</b> · {r.reason}</p>
            <button disabled={busy} onClick={async()=>{
              const stamp=++revision.current;
              wait(true);
              try {
                await call("critic",{id,remark:r.id,do:"reopen"});
                const updated=await call<Thread>("dialog",{id});
                if(stamp===revision.current)load(updated);
              }catch(e){fail(String(e))}finally{wait(false)}
            }}>Вернуть в работу</button>
          </details>)}
          {t.data.close_request && <details>
            <summary>Отчёт агента{t.coverage ? " · проверено кадров "+t.coverage.described+" из "+t.coverage.expected : ""}
              {!!t.continuity && " · открыто пунктов "+(t.continuity.open.length+t.continuity.blocked.length)}
            </summary>
            <p>{t.data.finish_reason || t.data.verified}</p>
            <p><b>Дальше</b> · {t.data.next}</p>
            {t.continuity && [...t.continuity.open,...t.continuity.blocked,...(t.continuity.unlinked||[]).map(x=>x.text)].map((item,i)=><p key={i}>• {item}</p>)}
            {!!t.coverage?.missing && <p>Без подтверждения критика · {t.coverage.missing}. Откройте вкладку «Критик» для сверки.</p>}
          </details>}
        </div>}
        {t?.continuity && tab==="Диалог" && (
          <Continuity key={id} report={t.continuity} pendingReport={!!t.data.close_request}
            idle={run?.warning==="quiet" && !run.busy && t.data.state==="active"}
            id={id} ready={connected} inspect={()=>view("Этапы")} />
        )}
        </div>
        {t?.data.continued_after_finish && (
          <div className="cr-notice" role="status">
            После запроса на завершение работа продолжилась. Нужна новая проверка.
            {!!t.data.late_images && <span> Обновлено изображений · {t.data.late_images} · {new Date(1000*(t.data.last_image_at || 0)).toLocaleTimeString("ru")}</span>}
          </div>
        )}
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
                  const previous=visible[i-1]
                  const grouped=!mine && previous?.kind===m.kind && m.created-previous.created<120 && day(previous.created)===day(m.created)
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
                        data-grouped={grouped}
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
                            (() => {
                              const parsed = parseBody(m.body);
                              return (
                                <>
                                  {parsed.text && (
                                    <div className="dm-text">{parsed.text}</div>
                                  )}
                                  {renderFiles(parsed.files)}
                                </>
                              );
                            })()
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
                      <label><input type="checkbox" checked={enterSend} onChange={e=>{sendOnEnter(e.target.checked);preferences.setItem("studio.enterSend",e.target.checked?"yes":"no")}}/>Отправлять по Enter</label>
                    </div>
                  </>
                )}
                <div className="dm-input">
                  {!!files.length && (
                    <div className="dm-attach-tray">
                      {files.map((f) => (
                        <div key={f} className="dm-attach-chip" title={f}>
                          {isImage(f) ? (
                            <button
                              className="dm-attach-open"
                              onClick={() => expand(f)}
                            >
                              <Preview name={f} thumb />
                              <span>{shortFile(leafName(f))}</span>
                            </button>
                          ) : (
                            <span className="dm-attach-open">
                              <FileIcon />
                              <span>{shortFile(leafName(f))}</span>
                            </span>
                          )}
                          <button
                            aria-label={"Убрать " + leafName(f)}
                            onClick={() => removeFile(f)}
                          >
                            <X />
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                  <textarea
                    aria-label="Сообщение агенту"
                    ref={input}
                    disabled={busy}
                    maxLength={2400}
                    rows={1}
                    placeholder={
                      uploading
                        ? "Копирую файлы…"
                        : kind === "message"
                          ? "Написать агенту…"
                          : "Комментарий к команде…"
                    }
                    value={text}
                    onPaste={onPaste}
                    onChange={(e) => change({ ...draft, text: e.target.value })}
                    onKeyDown={(e) => {
                      if (
                        (e.ctrlKey || e.metaKey || (enterSend && !e.shiftKey && !e.altKey && kind==="message")) &&
                        e.key === "Enter" &&
                        !e.nativeEvent.isComposing
                      ) {
                        e.preventDefault();
                        send();
                      }
                    }}
                  />
                  <div className="dm-row dm-actions">
                    <button className="dm-kind dm-ai" disabled={busy||uploading} onClick={()=>openPlanner(id)}>ИИ-задание</button>
                    {planner===id && t && <DialoguePlanner key={id} id={id} settings={t.data.spec} title={selected?.title||""} verified={t.data.verified} next={t.data.next}
                      initialText={text} limit={2400-fileSuffix.length-(files.length&&!text.trim()?1:0)}
                      close={()=>openPlanner("")} insert={value=>{change({...draftRef.current,text:value,kind:"message"});openPlanner("");input.current?.focus()}}/>}
                    <button
                      className="dm-kind"
                      disabled={busy}
                      aria-expanded={menu}
                      onClick={() => showMenu(!menu)}
                    >
                      <SlidersHorizontal />
                      {kind==="message"?"Команды":kinds[kind]}
                      <ChevronDown />
                    </button>
                    <button
                      className="dm-fast"
                      aria-label="Прикрепить файл"
                      title="Прикрепить фото или файл с компьютера"
                      disabled={busy || uploading}
                      onClick={async () => {
                        try {
                          const picked = await call<string[]>("pick");
                          if (picked?.length) await attachPaths(picked);
                        } catch (e) {
                          fail(String(e));
                        }
                      }}
                    >
                      <Paperclip />
                    </button>
                    <Attachments
                      value={files}
                      commit={(next) => change({ ...draftRef.current, files: next })}
                      active={false}
                      renderTrigger={(open) => (
                        <button
                          className="dm-fast"
                          aria-label="Обменник" title="Выбрать из обменника"
                          disabled={busy || uploading}
                          onClick={open}
                        >
                          <FolderOpen />
                        </button>
                      )}
                    />
                    {kind === "message" ? (
                      <button
                        className="dm-fast"
                        aria-label="Запросить превью" title="Запросить превью"
                        disabled={busy}
                        onClick={() => pickKind("preview")}
                      >
                        <Images />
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
                    <span className={body.length>2400?"dm-limit":""}>
                      {uploading
                        ? "Загрузка…"
                        : body.length > 2100
                          ? body.length + "/2400"
                          : enterSend&&kind==="message"?"Enter":"Ctrl + Enter"}
                    </span>
                    <button
                      className="dm-send"
                      title="Отправить"
                      aria-label="Отправить"
                      disabled={!body || busy || uploading || body.length>2400}
                      onClick={send}
                    >
                      <ArrowUp />
                    </button>
                  </div>
                </div>
                <p>
                  {body.length>2400 ? "Сократите текст или список файлов на "+(body.length-2400)+" симв." : !connected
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
                settings={data=>criticSettings({...data,title:selected?.title||id})}
                id={id}
                connected={connected}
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
              <><Recovery key={id} task={id} live /><ProjectFiles task={id} value={t.data.files || []} /></>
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
                {t.continuity && <Continuity report={t.continuity} detailed id={id} ready={connected}
                  idle={run?.warning==="quiet" && !run.busy && t.data.state==="active"}/>}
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
                          {typeof x.evidence==="string" && x.evidence.trim() && <small style={{display:"block"}}>Проверка · {x.evidence}</small>}
                        </p>
                      ))}
                    </>
                  ) : null}
                  {!!t.data.outcome_report?.length && <>
                    <h3>Проверки по отчёту агента</h3>
                    {t.data.outcome_report.map(row=><p key={row.id}>
                      <strong>{row.target}</strong> · {row.state==="verified"?"Проверено":row.state==="blocked"?"Заблокировано":"Не проверено"}
                      {row.evidence && <small style={{display:"block"}}>{row.evidence}</small>}
                    </p>)}
                  </>}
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
                  {!!t.activityWindows?.length && <article>
                    <h3>Активность · автоматически</h3>
                    <p>По 5 минут. Вызовы и изменения файлов не подтверждают готовность.</p>
                    {!!t.diagnostics?.since?.calls && <p>После {t.diagnostics.since.mark ? "отметки" : "старта"} · {t.diagnostics.since.calls} выз.</p>}
                    {t.activityWindows.map(({at,tools,files,failed})=>
                      <details key={at} style={{padding:"6px 0",overflowWrap:"anywhere"}}>
                        <summary style={{cursor:"pointer"}}>{new Date(at).toLocaleString("ru",{day:"numeric",month:"short",hour:"2-digit",minute:"2-digit"})} · {Object.values(tools).reduce((a,b)=>a+b,0)} выз. · {files.length} файл.{failed ? " · требуют проверки: "+failed : ""}</summary>
                        {Object.entries(tools).map(([tool,n])=><p key={tool}>{tool} × {n}</p>)}
                        {!!files.length && <p>{files.join(" · ")}</p>}
                      </details>)}
                  </article>}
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
      {zoom && <PictureViewer name={zoom} select={expand} pictures={[...new Set([
        ...messages.flatMap(m=>m.kind==="image"?[m.body]:parseBody(m.body).files.filter(isImage)),
        ...files.filter(isImage),zoom
      ])]}/>}
    </div>
  );
  function pickKind(v: string) {
    showMenu(false);
    change({ ...draft, kind: v });
    input.current?.focus();
  }
}


const jobLabel: Record<string,string> = {
  accepted:"Принято", running:"В работе", unknown:"Результат неизвестен", failed:"Ошибка", returned:"Получен ответ"
};

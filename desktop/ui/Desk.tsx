import {preferences, seenTasks} from "./preferences";
import { useEffect, useState } from "react";
import { call } from "./api";
import { ArrowUpRight, Bell, BellOff, Search } from "lucide-react";
export type Task = {
  project: string;
  state: string;
  title: string;
  reply: number;
  next: string;
  ts: number;
};
export const states: Record<string, string> = {
  active: "В работе",
  prepared: "Ожидает",
  done: "Готово",
  blocked: "Пауза",
};
export function useTasks() {
  const [tasks, set] = useState<Task[]>([]),
    [read, mark] = useState<Record<string, number>>(() =>
      seenTasks(),
    );
  const [alarmError,fail] = useState("");
  const [options,change] = useState(()=>({
    popups:preferences.getItem("alarmPopups")!=="no",
    seconds:Number(preferences.getItem("alarmSeconds"))||7,
    disabled:(()=>{try{const ids=JSON.parse(preferences.getItem("alarmDisabled")||"[]");return Array.isArray(ids)?ids:[]}catch{return []}})() as string[],
    minutes:Number(preferences.getItem("alarmMinutes"))||3,
    volume:Number(preferences.getItem("alarmVolume")??80),
    tones: (()=>{try{return JSON.parse(preferences.getItem("alarmTones")||"{}")||{}}catch{return {}}})() as Record<string,string>,
    audio:preferences.getItem("alarmSound")!=="no",
    updates:preferences.getItem("alarmUpdates")==="yes"
  }));
  const [alerts, toggle] = useState(
    preferences.getItem("desktopAlerts") !== "no",
  );
  useEffect(() => {
    let alive = true,
      loading = false;
    async function tick() {
      if (loading) return;
      loading = true;
      try {
        const rows = await call<Task[]>("activity");
        if (alive && Array.isArray(rows)) set(rows.filter(t=>t && typeof t.project==="string"));
      } catch {
      } finally {
        loading = false;
      }
    }
    tick();
    const timer = setInterval(tick, 4000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, []);
  useEffect(() => {
    preferences.setItem("alarmPopups",options.popups?"yes":"no");
    preferences.setItem("alarmSeconds",String(options.seconds));
    preferences.setItem("alarmDisabled",JSON.stringify(options.disabled));
    preferences.setItem("desktopAlerts", alerts ? "yes" : "no");
    preferences.setItem("alarmVolume",String(options.volume));
    preferences.setItem("alarmTones",JSON.stringify(options.tones));
    preferences.setItem("alarmMinutes", String(options.minutes));
    preferences.setItem("alarmSound", options.audio?"yes":"no");
    preferences.setItem("alarmUpdates", options.updates?"yes":"no");
    let stopped=false, retry:number;
    async function configure(){
      try {
        await call("alerts",{enabled:alerts,...options});
        if(!stopped)fail("");
      } catch(e){
        if(!stopped){fail(String(e));retry=window.setTimeout(configure,4000)}
      }
    }
    void configure();
    return ()=>{stopped=true;clearTimeout(retry)};

  }, [alerts,options]);
  const unread = tasks.filter((t) => t.reply > (read[t.project] || 0));
  function seen(id: string, n: number) {
    mark((old) => {
      if (!n || old[id] >= n) return old;
      const next = { ...old, [id]: n };
      preferences.setItem("seenTasks", JSON.stringify(next));
      return next;
    });
  }
  return { tasks, unread, seen, alerts, toggle, options, change, alarmError };
}
export function Desk({
  model,
  open,
}: {
  model: ReturnType<typeof useTasks>;
  open: (id: string) => void;
}) {
  const [query, filter] = useState(""),
    [mode, choose] = useState("");
  const { tasks, unread, alerts, toggle } = model;
  const newReplies = new Set(unread);
  const rows = tasks.filter(
    (t) =>
      (!mode || (mode === "new" && newReplies.has(t)) || mode === t.state) &&
      [t.title, t.project]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  ).sort((a,b)=>Number(newReplies.has(b))-Number(newReplies.has(a))||b.ts-a.ts);
  return (
    <div className="desk">
      <div className="desk-head">
        <h2>Задачи{tasks.length>0?" · "+tasks.length:""}</h2>
        <button aria-pressed={alerts} onClick={() => toggle(!alerts)}>
          {alerts ? <Bell /> : <BellOff />} Уведомления ·{" "}
          {alerts ? "вкл" : "выкл"}
        </button>
      </div>
      <div className="desk-head filters">
        {[
          ["", "Все"],
          ["active", "В работе"],
          ["new", "Новые ответы"],
          ["blocked", "На паузе"],
        ].map(([key, title]) => (
          <button
            key={key}
            aria-pressed={mode === key}
            onClick={() => choose(key)}
          >
            {title} {key === "new" ? unread.length : ""}
          </button>
        ))}
        <label>
          <Search />
          <input
            placeholder="Найти задачу"
            value={query}
            onChange={(e) => filter(e.target.value)}
          />
        </label>
      </div>
      <div className="tasks">
        {!rows.length && (
          <p>
            {tasks.length
              ? <>Нет подходящих задач. <button onClick={()=>{filter("");choose("")}}>Сбросить фильтры</button></>
              : "Создайте задание с историей. Здесь появятся этапы, ответы и превью."}
          </p>
        )}
        {rows.map((t) => (
          <button key={t.project} title={t.project} data-unread={newReplies.has(t)} data-state={t.state} onClick={() => open(t.project)}>
            <span>
              {newReplies.has(t) ? "Ответ" : states[t.state] || t.state}
            </span>
            <div>
              <b>{t.title || t.project}</b>
              {t.next && <p title={t.next}>{t.next}</p>}
            </div>
            <ArrowUpRight />
          </button>
        ))}
      </div>
    </div>
  );
}

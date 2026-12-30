import { ApiRoute, useRoute } from "../../src/ApiRoute";
import { ModelSwitch } from "../../src/ModelSwitch";
import { models, type Model } from "../../src/nyx";
import { useEffect, useState } from "react";
import "./notifications.css";
import waves from "./sound-waves.json";
import { Bell, BellOff, Moon, PanelsTopLeft, Timer, Volume2, Play, AudioLines, Radio, ScanEye, MessagesSquare, Image as ImageIcon } from "lucide-react";
import { call } from "./api";
import type { useTasks } from "./Desk";

export type Feed = {
  detached?: string[];
  renders?: {id:string;state:string;done:number;total:number;camera:string}[];
  error: string;
  sound?:string;
  target?: {id:number;task:string;kind:string};
  muted: number;
  runs: { task: string; seconds: number; busy: boolean; warning: string; activity?:string; warningAge?:number }[];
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
  open: (task: string, kind?:string) => void;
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
  const [soundModel, selectModel] = useState<Model>(() => {
    try {
      const id = localStorage.getItem("studio.signal.model");
      if (id === "claude-haiku-5-5" || id === "glm-5.3-flash") return id;
    } catch { /* storage may be unavailable */ }
    return "glm-5.3-flash";
  });
  const hasKey=useRoute(soundModel);
  const hasHaiku=useRoute("claude-haiku-5-5");
  useEffect(()=>{
    if(!working && soundModel==="glm-5.3-flash" && !hasKey && hasHaiku)
      selectModel("claude-haiku-5-5");
  },[hasKey,hasHaiku,working,soundModel]);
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
      window.setTimeout(()=>set(""),3600);
      set(
        action === "alarm_test"
          ? options.volume ? "Проверяем окно и звук…" : "Для проверки звука поднимите громкость."
          : "",
      );
    } catch (e) {
      set(String(e));
    }
  }
  const [tab, selectTab] = useState("События");
  const [listening, listen] = useState("");
  const [filter, setFilter] = useState("Все");
  const muted = !!feed?.muted;
  const flag = !alerts ? "Отключены" : muted ? "Пауза · "+Math.ceil((feed?.muted||0)/60)+" мин" :
    !options.popups && (!options.audio || !options.volume) ? "Только журнал" : "Включены";
  const soundWarning = !options.audio ? "Звук событий выключен" : !options.volume ? "Громкость на нуле" : "";
  const groups = [
    ["Связь", [["quiet","Агент молчит","orbit"],["lost","Обрыв связи","prism"],["back","Агент вернулся","mint"],["long","Долгая операция","scan"]]],
    ["Задача", [["done","Итоговый отчёт","beam"],["blocked","Нужна помощь","prism"],["reply","Ответ в диалоге","relay"]]],
    ["Критик", [["critic_ok","Проверка пройдена","mint"],["critic_fix","Есть замечания","scan"],["critic_error","Ошибка проверки","prism"]]],
    ["Обновления", [["image","Новое превью","mist"],["progress","Прогресс","ember"]]]
  ] as const;
  const presets:Record<string,string>={relay:"Бамбук",orbit:"Сонар",beam:"Кристалл",ember:"Бас",mint:"Пузырьки",prism:"Фарфор",mist:"Роса",scan:"Сканер"};
  const classic:Record<string,string>={echo:"Эхо",glass:"Стекло",rise:"Взлёт",drop:"Спуск",pulse:"Пульс",dew:"Капля"};
  const names:Record<string,string>={...presets,...classic,...signals,off:"Без звука"};
  const selected=(event:string, fallback:string)=>names[options.tones[event]]?options.tones[event]:fallback;
  const disabled=(key:string)=>options.disabled.includes(key) || (!options.updates && ["image","progress"].includes(key));
  function enable(key:string){
    const off=disabled(key);
    let ids=options.disabled.filter(k=>k!==key);
    const update=["image","progress"].includes(key);
    if(!off) ids.push(key);
    if(update && off && !options.updates)ids.push(key==="progress"?"image":"progress");
    change({...options,disabled:[...new Set(ids)],updates:options.updates||update});
  }
  async function preview(tone:string) {
    if(!options.volume){set("Поднимите громкость, чтобы послушать сигнал.");return}
    listen(tone);
    try{await call("tone_preview",{tone});set("")} catch(e){set(String(e))}
    setTimeout(()=>listen(old=>old===tone?"":old),durations[tone]||950);
  }
  function play(tone:string,title:string){
    return <button className={"ntf-play "+(tone===listening?"playing":"")} disabled={tone==="off"} onClick={()=>preview(tone)}
      title={"Послушать · "+title} aria-label={"Послушать · "+title}>{tone===listening?<AudioLines/>:<Play/>}</button>
  }
  function sw(label:string,on:boolean,click:()=>void){
    return <button className="ntf-sw" role="switch" aria-label={label} aria-checked={on} onClick={click}><i/></button>
  }
  const icons=[Radio,MessagesSquare,ScanEye,ImageIcon];
  const filtered=latest.filter(e=>filter==="Все"||groups.some(([name,items])=>name===filter&&items.some(([id])=>id===e.kind)));
  return (
    <section className="alert-options ntf">
      <div className="ntf-top">
        <div className="ntf-heading">
          <span className="ntf-bell">{alerts&&!muted?<Bell/>:<BellOff/>}</span>
          <div><h3>Уведомления агента</h3><small>{flag} · Studio следит за задачами в трее</small></div>
          {alerts&&<button onClick={()=>act("alarm_mute")} className="ntf-mute"><Moon/>{muted?"Возобновить":"Пауза на 30 мин"}</button>}
          {sw("Все уведомления",alerts,()=>toggle(!alerts))}
        </div>
        <div className="ntf-controls">
          <div><div className="ntf-label"><Volume2/>Звук {sw("Звук событий",options.audio,()=>change({...options,audio:!options.audio}))}</div>
            <div className="ntf-range"><input aria-label="Громкость" type="range" min="0" max="100" value={options.volume} onChange={e=>change({...options,volume:+e.target.value})}/><b>{options.volume}%</b></div>
          </div>
          <div><div className="ntf-label"><PanelsTopLeft/>Окно {sw("Всплывающие окна",options.popups,()=>change({...options,popups:!options.popups}))}</div>
            <div className="ntf-seg">{[4,7,12].map(n=><button key={n} disabled={!options.popups} aria-pressed={n===options.seconds} onClick={()=>change({...options,seconds:n})}>{n} с</button>)}</div>
          </div>
          <div><div className="ntf-label"><Timer/>Нет запросов</div>
            <select aria-label="Порог паузы" value={options.minutes} onChange={e=>change({...options,minutes:+e.target.value})}>
              {[3,5,8,15,30].map(n=><option key={n} value={n}>Через {n} мин</option>)}</select>
          </div>
        </div>
        <div className="ntf-test">
          <button onClick={()=>act("alarm_test")}><AudioLines/>Проверить сигнал</button>
          <small>{soundWarning || "Тест включает звук и окно даже на паузе."} {feed?.sound}</small>
          <details><summary>Нет звука?</summary><p>Поднимите громкость и нажмите «Проверить сигнал». В микшере Windows проверьте устройство вывода и громкость engine.exe. Для обычных событий включите уведомления и звук, снимите паузу и проверьте выбранный сигнал в списке ниже.</p></details>
        </div>
        {(feed?.error||model.alarmError||msg)&&<p role="status">{feed?.error||model.alarmError||msg}</p>}
      </div>
      <nav className="ntf-tabs">{["События","Звуки","Журнал"].map(n=><button key={n} aria-pressed={tab===n} onClick={()=>selectTab(n)}>{n}<small>{n==="Журнал"?latest.length:n==="События"?groups.flatMap(([,items])=>[...items]).filter(([id])=>!disabled(id)).length:Object.keys(names).length-1}</small></button>)}</nav>
      {tab==="События"&&<>
        <div className="ntf-tip"><span>Пауза может означать, что агент пишет код. При занятом редакторе напомним через {Math.max(30,options.minutes*2)} мин.</span>
        <button onClick={()=>change({...options,tones:{}})}>Сбросить звуки</button></div>
        <div className="ntf-groups">
          {groups.map(([group,items],i)=>{const Icon=icons[i];return <section key={group}>
            <h4><Icon/>{group}</h4>
            {items.map(([id,label,fallback])=>{
              const tone=selected(id,fallback);
              return <div className="ntf-row" key={id} data-off={disabled(id)}>
                {sw(label,!disabled(id),()=>enable(id))}
                <span>{label}</span>
                <select value={tone} aria-label={"Звук · "+label} onChange={e=>change({...options,tones:{...options.tones,[id]:e.target.value}})}>
                  <option value="off">Без звука</option>
                  {[presets,classic,signals].map((items,j)=>Object.keys(items).length>0&&<optgroup key={j} label={["Sound","Классика","Мои звуки"][j]}>
                    {Object.entries(items).map(([v,n])=><option key={v} value={v}>{n}</option>)}</optgroup>)}
                </select>{play(tone,label)}
              </div>
            })}
          </section>})}
        </div>
      </>}
      {tab==="Звуки"&&<>
        <div className="ntf-tip"><span>Sound · 8 новых сигналов. Слушайте без интернета и ключа. Назначить звук можно в «Событиях».</span></div>
        <div className="ntf-pack">{Object.entries(presets).map(([key,name],i)=><button key={key} className={listening===key?"playing":""} onClick={()=>preview(key)}>
          <span>{listening===key?<AudioLines/>:<Play/>}</span>
          <div><b>{name}</b><small>{["Двойной стук","Мягкое эхо","Светлый звон","Низкий импульс","Два всплеска","Три щелчка","Капля","Короткий скан"][i]}</small></div>
          <div aria-hidden className="ntf-wave">{(waves as Record<string, number[]>)[key].map((v,j)=><i key={j} style={{height:v+"%"}}/>)}</div></button>)}</div>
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
        <ApiRoute model={soundModel}/>
        <p>
          В Nyxos отправляются описание и длительность сигнала. Каждый запрос оплачивается
          отдельно. Studio синтезирует короткий сигнал локально.{" "}
          При 300 токенах на входе и 500 на выходе ≈ {"$" + ((models[soundModel].input * 300 + models[soundModel].output * 500) / 1e6).toFixed(5)}.
        </p>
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
              !hasKey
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
        <p>Созданные сигналы доступны на вкладке «События».</p>
      </details>
      </>}
      {tab==="Журнал"&&<>
        <div className="ntf-tip">Последние 20 событий с запуска Studio, включая события на паузе.</div>
        <div className="ntf-seg">{["Все",...groups.map(([name])=>name)].map(n=><button key={n} aria-pressed={filter===n} onClick={()=>setFilter(n)}>{n}</button>)}</div>
        <div className="ntf-log">
          {!filtered.length&&<p>Событий пока нет</p>}
          {filtered.map(e=><article key={e.id}>
            <time>{new Date(e.at*1000).toLocaleTimeString("ru")}</time>
            <div><b>{e.title}</b><small>{tasks.find(t=>t.project===e.task)?.title?.slice(0,64)||e.hint}</small></div>
            {e.task&&<button onClick={()=>open(e.task,e.kind)}>{e.kind.startsWith("critic_")?"К критике":"В диалог"} →</button>}
          </article>)}
        </div>
      </>}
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
  open: (task: string, kind?:string) => void;
  compact?: boolean;
  settings: () => void;
}) {
  const [seen, mark] = useState(0);
  if (!feed) return null;
  const recent = feed.events.find(e=>Date.now()-e.at*1000 < 30000 && !["quiet","long","test","progress","image"].includes(e.kind));
  return (
    <>
      {feed.renders?.filter(j=>!compact || !["done","error"].includes(j.state)).map(j=>(
        <div key={j.id} className={"agent-line "+(["error","stale"].includes(j.state)?"attention":"")}>
          <span title={j.id}>Blender · {j.state==="done"?"Готово":j.state==="error"?"Ошибка рендера":j.state==="stale"?"Давно нет новых кадров":j.state==="queued"?"Запускается":"Рендер"} · {j.done}/{j.total} {j.camera}</span>
          <progress aria-label={"Кадры "+j.id} max={j.total} value={j.done} style={{width:100,accentColor:"var(--accent)"}}/>
        </div>
      ))}
      {feed.runs.filter(r=>r.warning ? (r.warningAge??r.seconds)<90 : !compact && (r.busy || r.seconds<45))
        .sort((a,b)=>Number(!!b.warning)-Number(!!a.warning)||Number(b.busy)-Number(a.busy)||a.seconds-b.seconds)
        .slice(0,2).map((r) => (
        <div
          key={r.task}
          className={"agent-line " + (r.warning ? "attention" : "")}
        >
          <span>
            {(activityLabels[r.activity || ""] || (r.warning === "long"
              ? "Долгая операция"
              : r.warning
                ? "Агент давно не на связи"
                : r.busy
                  ? "Редактор выполняет запрос"
                  : "Последний запрос"))}{" "}
            ·{" "}
            {r.seconds < 60
              ? "меньше минуты"
              : Math.floor(r.seconds / 60) + " мин"}
            {r.busy ? "" : " назад"}
          </span>
          <button onClick={() => open(r.task)}>{r.warning==="quiet"?"Открыть продолжение":"Диалог"}</button>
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
              <button onClick={() => open(recent.task,recent.kind)}>Открыть</button>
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


export const activityLabels: Record<string,string> = {
  review:"Идёт проверка критика", files:"Обновлены файлы", render:"Фоновый рендер",
  writing:"Агент пишет код", approval:"Ждёт вашего решения"
};

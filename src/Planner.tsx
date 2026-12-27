import { useEffect, useState, useRef } from "react";
import {
  PlannerError,
  sensitive,
  analyze,
  estimate,
  models,
  Model,
} from "./nyx";
import type { Spec } from "./tasks";
type Choice = Model | "local";
type Result = Awaited<ReturnType<typeof analyze>> & { signature: string };
export function usePlanner(
  spec: Spec,
  vault?: (action: string, fields?: object) => Promise<string>,
) {
  const [choice, choose] = useState<Choice>("local"),
    [key, update] = useState(""),
    [notice, tell] = useState(""),
    [busy, setBusy] = useState(false),
    [result, save] = useState<Result>(),
    [error, fail] = useState("");
  const [diagnostic, details] = useState("");
  const [context, describe] = useState(""),
    [reading, read] = useState(false);
  const manualKey = useRef(false);
  const [origin, remember] = useState("");
  const sourceKey = JSON.stringify(spec.source) || "";
  const visible = sourceKey === origin ? context : "";
  const changeContext = (v: string) => {
    remember(sourceKey);
    describe(v.slice(0, 4000));
  };
  async function snapshot() {
    if (!vault) return;
    read(true);
    details("");
    fail("");
    try {
      const data: any = await vault("snapshot", {
        editors:
          spec.engine === "unity" || spec.engine === "blender"
            ? [spec.engine]
            : ["unity", "blender"],
      });
      if (spec.source) {
        const prev: any = await vault("load", spec.source);
        data.previous = {
          verified: prev.data.verified,
          next: prev.data.next,
          issues: prev.data.issues,
        };
      }
      changeContext(JSON.stringify(data, null, 2));
    } catch {
      fail("Проверьте мост и доступность исходной работы.");
    } finally {
      read(false);
    }
  }
  const controller = useRef<AbortController | null>(null);
  const signature = JSON.stringify([
    spec.task,
    spec.engine,
    spec.mode,
    spec.quality,
    spec.freedom,
    spec.save,
    spec.web,
    spec.paid,
    visible,
    sourceKey,
    choice,
  ]);
  const current = result?.signature === signature ? result : undefined;
  useEffect(() => {
    details("");
    fail("");
    return () => controller.current?.abort();
  }, [signature]);
  useEffect(() => {
    let alive = true;
    function sync(){
      if(vault && !manualKey.current) vault("nyx_read").then(k=>{
        if(!alive || manualKey.current) return;
        update(k||"");
        tell(k?"Используется общий ключ Studio.":"");
      }).catch(()=>{if(alive)tell("Не удалось прочитать ключ Studio.")});
    }
    sync();
    window.addEventListener("focus",sync);
    return () => {
      alive = false;
      window.removeEventListener("focus",sync);
    };
  }, [vault,choice]);
  async function storeKey(remove: boolean) {
    try {
      if (vault)
        await vault(
          remove ? "nyx_delete" : "nyx_save",
          remove ? {} : { key: key.trim() },
        );
      manualKey.current=false;
      if (remove) update("");
      tell(
        remove
          ? "Ключ удалён."
          : "Ключ сохранён для текущего пользователя Windows.",
      );
    } catch {
      tell("Проверьте ключ и доступ к хранилищу Windows.");
    }
  }
  async function run() {
    if (choice === "local" || busy || current) return;
    const c = new AbortController();
    controller.current = c;
    const timeout = setTimeout(() => c.abort("timeout"), 45000);
    setBusy(true);
    details("");
    fail("");
    try {
      const shared=vault?await vault("nyx_read"):undefined;
      const useTyped=manualKey.current || !vault;
      const activeKey=useTyped?key.trim():shared?.trim()||"";
      if(!useTyped) update(activeKey);
      if(!activeKey) throw Error("Общий ключ удалён. Введите ключ или выберите «Без ИИ».");
      if(c.signal.aborted)return;
      const data = await analyze(spec, choice, activeKey, c.signal, visible);
      if (!c.signal.aborted) {
        save({ ...data, signature });
        if(vault)try{
          if(await vault("nyx_read")!==shared){
            tell("Общий ключ изменился во время подбора. Новый ключ сохранён.");
            return;
          }
          if(useTyped && shared!==activeKey)await vault("nyx_session",{key:activeKey});
          manualKey.current=false;
          tell("Используется общий ключ Studio.")
        }catch{tell("Подбор выполнен. Общий ключ не обновлён.")}
      }
    } catch (e) {
      if (!c.signal.aborted && e instanceof PlannerError) details(e.raw);
      if (!c.signal.aborted || c.signal.reason === "timeout")
        fail(e instanceof Error ? e.message : "Ошибка подбора.");
    } finally {
      clearTimeout(timeout);
      setBusy(false);
    }
  }
  const panel = (
    <div className="nt-card nyx">
      <div className="nt-row">
        <b>Планировщик</b>
        <div>
          {(["local", ...Object.keys(models)] as Choice[]).map((id) => (
            <button
              key={id}
              aria-pressed={choice === id}
              onClick={() => choose(id)}
            >
              {id === "local" ? "Без ИИ" : models[id].title}
            </button>
          ))}
        </div>
      </div>
      {choice !== "local" && (
        <>
          <p>
            По кнопке подбора Nyxos получит задачу, настройки, каталог навыков и добавленный контекст. Уберите секреты.
          </p>
          <details className="nt-context">
            <summary>{visible?"Контекст добавлен · "+visible.length+" симв.":"Добавить контекст проекта"}</summary>
            <div className="nt-plan">
            {vault && (
              <button disabled={busy || reading} onClick={snapshot}>
                {reading
                  ? "Читаю сцену…"
                  : "Получить контекст редактора" +
                    (spec.source ? " и прошлой работы" : "")}
              </button>
            )}
            <label>
              Контекст проекта · необязательно
              <textarea
                maxLength={4000}
                rows={visible ? 5 : 1}
                value={visible}
                placeholder="Версии, открытая сцена, особенности проекта…"
                onChange={(e) => changeContext(e.target.value)}
              />
            </label>
            {visible && (
              <>
                <p>
                  Этот текст уйдёт в Nyxos вместе с заданием. Проверьте имена и
                  удалите лишнее.
                </p>
                <button onClick={() => changeContext("")}>
                  Очистить контекст
                </button>
              </>
            )}
            </div>
          </details>
          <div className="nyx-key">
            <input
              type="password"
              autoComplete="off"
              aria-label="API-ключ Nyxos"
              placeholder="Личный API-ключ Nyxos"
              maxLength={512}
              value={key}
              disabled={busy}
              onChange={(e) => {
                manualKey.current=true;
                update(e.target.value);
                tell("");
                details("");
                fail("");
              }}
            />
            {vault&&!!key&&<button disabled={busy||key.trim().length<12} onClick={async()=>{try{await vault("nyx_session",{key:key.trim()});manualKey.current=false;tell("Общий ключ подключён до выхода из Studio.")}catch{tell("Проверьте ключ")}}}>До выхода</button>}
            {vault && !!key && (
              <button
                disabled={busy || key.trim().length < 12}
                onClick={() => storeKey(false)}
              >
                Сохранить в Windows
              </button>
            )}
            {!!key && <button disabled={busy} onClick={() => {
              if(vault && manualKey.current){
                manualKey.current=false;
                update("");tell("");fail("");
                vault("nyx_read").then(k=>{if(!manualKey.current){update(k||"");tell(k?"Используется общий ключ Studio.":"")}}).catch(()=>tell("Не удалось прочитать ключ Studio."));
              }else void storeKey(true)
            }}>
              {vault&&!manualKey.current?"Удалить общий ключ":"Очистить"}
            </button>}
          </div>
          <p role="status">{notice || (vault?"После успешного подбора ключ доступен во всей Studio до выхода.":"Ключ только в памяти окна.")}</p>
          <div className="nyx-key">
            <button
              className="nyx-run"
              onClick={run}
              disabled={
                reading || busy || !key.trim() || !spec.task || !!current
              }
            >
              {busy
                ? "Подбираю…"
                : current
                  ? "Подбор завершён"
                  : error?"Повторить подбор":"Подобрать через ИИ"}
            </button>
            <small>
              {current
                ? current.bill == null
                  ? "Nyxos не сообщил расход токенов"
                  : "По токенам ≈ $" + current.bill.toFixed(6)
                : "Один подбор ≈ $" +
                  estimate(spec, choice, visible).toFixed(6)}
            </small>
          </div>
          {current?.notes.map((note) => (
            <p key={note} role="status">
              {note}
            </p>
          ))}
          {(current?.raw || diagnostic) && (
            <details>
              <summary>Посмотреть ответ модели</summary>
              <pre
                style={{
                  whiteSpace: "pre-wrap",
                  overflowWrap: "anywhere",
                  maxHeight: 280,
                  overflow: "auto",
                }}
              >
                {current?.raw || diagnostic}
              </pre>
            </details>
          )}
          {error && (
            <p role="alert">
              {error} Можно выбрать бесплатный локальный режим.
            </p>
          )}
          {current && (
            <details className="nt-result">
              <summary>Проверить и изменить план</summary>
              <div className="nt-plan">
              <strong>
                {current.hints.skills.length
                  ? "✓ Навыков выбрано · " + current.hints.skills.length
                  : "✓ План сохранён"}
              </strong>
              <p>{current.hints.skills.join(" · ")}</p>
              {current.hints.plan &&
                (
                  [
                    "goal",
                    "priority",
                    "steps",
                    "checks",
                    "reason",
                    "scope",
                    "conflicts",
                    "strategy",
                  ] as const
                ).map((field, i) => (
                  <label key={field}>
                    {
                      [
                        "Результат",
                        "Первый этап",
                        "Порядок работы",
                        "Как проверить",
                        "Почему эти навыки",
                        "Сложность и объём",
                        "Противоречия и решения",
                        "Стратегия выполнения",
                      ][i]
                    }
                    <textarea
                      rows={2}
                      maxLength={600}
                      value={current.hints.plan![field]}
                      onChange={(e) => {
                        const value = e.target.value;
                        if (
                          sensitive(value) ||
                          (key.trim().length >= 12 &&
                            value.includes(key.trim()))
                        )
                          return;
                        save({
                          ...current,
                          hints: {
                            ...current.hints,
                            plan: { ...current.hints.plan!, [field]: value },
                          },
                        });
                      }}
                    />
                  </label>
                ))}
              </div>
            </details>
          )}
        </>
      )}
    </div>
  );
  return {
    panel,
    busy, local:()=>choose("local"),
    hints: current?.hints,
    pending: choice !== "local" && !current,
    containsKey: key.trim().length >= 12 && spec.task.includes(key.trim()),
  };
}

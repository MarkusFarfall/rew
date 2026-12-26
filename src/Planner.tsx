import { useEffect, useState, useRef } from "react";
import { sensitive, analyze, estimate, models, Model } from "./nyx";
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
  const controller = useRef<AbortController | null>(null);
  const signature = JSON.stringify([spec.task, spec.engine, spec.mode, choice]);
  const current = result?.signature === signature ? result : undefined;
  useEffect(() => {
    fail("");
    return () => controller.current?.abort();
  }, [signature]);
  useEffect(() => {
    let alive = true;
    if (vault)
      vault("nyx_read")
        .then((k) => {
          if (alive && k) {
            update((old) => old || k);
            tell("Ключ загружен из Windows.");
          }
        })
        .catch(() => {
          if (alive) tell("Не удалось прочитать ключ Windows.");
        });
    return () => {
      alive = false;
    };
  }, [vault]);
  async function storeKey(remove: boolean) {
    try {
      if (vault)
        await vault(
          remove ? "nyx_delete" : "nyx_save",
          remove ? {} : { key: key.trim() },
        );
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
    fail("");
    try {
      const data = await analyze(spec, choice, key.trim(), c.signal);
      if (!c.signal.aborted) save({ ...data, signature });
    } catch (e) {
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
        <b>Подбор навыков</b>
        <div>
          {(["local", ...Object.keys(models)] as Choice[]).map((id) => (
            <button
              key={id}
              aria-pressed={choice === id}
              onClick={() => choose(id)}
            >
              {id === "local" ? "Локально · бесплатно" : models[id].title}
            </button>
          ))}
        </div>
      </div>
      {choice !== "local" && (
        <>
          <p>
            Nyxos получит текст задачи, режим, редактор и каталог навыков.
            Уберите секреты из описания. Отправка только по кнопке ниже.
          </p>
          <div className="nyx-key">
            <input
              type="password"
              autoComplete="off"
              aria-label="API-ключ Nyxos"
              placeholder="Личный API-ключ Nyxos"
              maxLength={512}
              value={key}
              onChange={(e) => {
                update(e.target.value);
                tell("");
                fail("");
              }}
            />
            {vault && (
              <button
                disabled={busy || key.trim().length < 12}
                onClick={() => storeKey(false)}
              >
                Сохранить в Windows
              </button>
            )}
            <button disabled={busy} onClick={() => storeKey(true)}>
              Удалить ключ
            </button>
          </div>
          <p role="status">{notice || "Ключ только в памяти окна."}</p>
          <div className="nyx-key">
            <button
              className="nyx-run"
              onClick={run}
              disabled={busy || !key.trim() || !spec.task || !!current}
            >
              {busy
                ? "Подбираю…"
                : current
                  ? "Навыки применены"
                  : "Подобрать через ИИ"}
            </button>
            <small>
              {current
                ? current.bill == null
                  ? "Nyxos не сообщил расход токенов"
                  : "По токенам ≈ $" + current.bill.toFixed(6)
                : "Один подбор ≈ $" + estimate(spec, choice).toFixed(6)}
            </small>
          </div>
          {error && (
            <p role="alert">
              {error} Можно выбрать бесплатный локальный режим.
            </p>
          )}
          {current && (
            <div className="nt-plan">
              <strong>
                ✓ Подбор готов · {current.hints.skills.length} навыков
              </strong>
              <p>{current.hints.skills.join(" · ")}</p>
              {current.hints.plan &&
                (
                  ["goal", "priority", "steps", "checks", "reason"] as const
                ).map((field, i) => (
                  <label key={field}>
                    {
                      [
                        "Результат",
                        "Первый этап",
                        "Порядок работы",
                        "Как проверить",
                        "Почему эти навыки",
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
          )}
        </>
      )}
    </div>
  );
  return {
    panel,
    hints: current?.hints,
    pending: choice !== "local" && !current,
    containsKey: key.trim().length >= 12 && spec.task.includes(key.trim()),
  };
}

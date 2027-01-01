import {preferences, temporary} from "./preferences";
import { useEffect, useState } from "react";
import { Copy, FolderOpen, Eye } from "lucide-react";
import { PROFILES, Options } from "../../src/prompts/profiles";
import { buildPrompt, DEFAULT_KIT_URL } from "../../src/prompts/build";
import { multiEngine } from "../../src/prompts/editors";
import { gameFields, gameValues } from "../../src/prompts/direction";
import {
  applyPreset,
  presetList,
  picked,
  toggleModule,
} from "../../src/presets";
import {
  available,
  features,
  skillsFor,
  selected,
} from "../../src/prompts/modules";
import { call, Notify } from "./api";
const defaults: Options = {
  engine: "auto",
  mode: "full",
  save: true,
  extraSkills: "",
  depth: "standard",
  modules: {},
  choices: {},
  duration: 10,
  fps: 30,
  resolution: "1920×1080",
  scene: false,
  still: false,
  video: false,
  paid: false,
  kitUrl: DEFAULT_KIT_URL,
  outDir: "",
};
const editors = {
  auto: "Авто",
  unity: "Unity",
  blender: "Blender",
  both: "Оба",
};
export default function Builder({
  ready,
  say,
}: {
  ready: boolean;
  say: Notify;
}) {
  const [id, pick] = useState(preferences.getItem("profile") || "universal"),
    [o, set] = useState<Options>(() => {
      try {
        return {
          ...defaults,
          ...JSON.parse(temporary.getItem("profileOptions") || "{}"),
        };
      } catch {
        return defaults;
      }
    }),
    [task, write] = useState(temporary.getItem("draft") || ""),
    [preview, show] = useState(false),
    [en, lang] = useState(false);
  useEffect(
    () => { temporary.setItem("profileOptions", JSON.stringify(o)) },
    [o],
  );
  const [query, search] = useState("");
  const profile = PROFILES.find((p) => p.id === id) || PROFILES[0];
  const presets = presetList(id, o) || [],
    multiple = multiEngine.includes(id);
  const choice = (key: string, value: string) => {
    const choices = { ...o.choices, [key]: value };
    if (!value) delete choices[key];
    if (
      key === "game:dimension" &&
      !gameValues(gameFields[2], { ...o, choices }).includes(
        choices["game:camera"],
      )
    )
      delete choices["game:camera"];
    set({ ...o, choices });
  };
  const check = (label: string, value: boolean, fn: () => void) => (
    <label className="check">
      <input type="checkbox" checked={value} onChange={fn} />
      {label}
    </label>
  );
  function prompt(copy: boolean) {
    return buildPrompt({
      profile,
      lang: en ? "en" : "ru",
      task,
      options: o,
      connection: ready
        ? copy
          ? "{{BRIDGE_CONNECT}}"
          : "••• Подключение будет добавлено при копировании •••"
        : "",
    });
  }
  async function copy() {
    try {
      await call("copy", { text: prompt(true), connect: ready });
      say(
        ready
          ? "Промт с подключением скопирован"
          : "Промт без подключения скопирован",
      );
    } catch (e) {
      say(String(e));
    }
  }
  return (
    <section className="generator">
      <div className="card form">
        <input
          type="search"
          value={query}
          onChange={(e) => search(e.target.value)}
          placeholder="Поиск по профилям, например анимация или игра"
        />
        {query && (
          <div className="chips">
            {PROFILES.filter((p) =>
              [p.name.ru, p.name.en, ...p.keywords]
                .join(" ")
                .toLowerCase()
                .includes(query.toLowerCase()),
            ).map((p) => (
              <button
                key={p.id}
                onClick={() => {
                  pick(p.id);
                  preferences.setItem("profile", p.id);
                  search("");
                  set(defaults);
                }}
              >
                {p.name.ru}
              </button>
            ))}
          </div>
        )}
        <div className="line">
          <label>
            Профиль
            <select
              value={id}
              onChange={(e) => {
                pick(e.target.value);
                preferences.setItem("profile", e.target.value);
                set(defaults);
              }}
            >
              {PROFILES.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name.ru} ·{" "}
                  {multiEngine.includes(p.id)
                    ? "Выбор редактора"
                    : editors[p.area === "all" ? "auto" : p.area]}
                </option>
              ))}
            </select>
          </label>
          {multiple && (
            <label>
              Редактор
              <select
                value={o.engine}
                onChange={(e) =>
                  set({ ...o, engine: e.target.value as Options["engine"] })
                }
              >
                {Object.entries(editors).map(([v, n]) => (
                  <option key={v} value={v}>
                    {n}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        <p>{profile.tagline.ru}</p>
        <label>
          Что нужно сделать?
          <textarea
            value={task}
            placeholder={profile.example.ru}
            onChange={(e) => {
              write(e.target.value);
              temporary.setItem("draft", e.target.value);
            }}
          />
        </label>
        {!!presets.length && (
          <div>
            <strong>Результат</strong>
            <div className="chips">
              {presets.map((p) => (
                <button
                  key={p.title}
                  title={p.detail}
                  className={picked(id, o).includes(p) ? "chosen" : ""}
                  onClick={() => set(applyPreset(id, p, o))}
                >
                  {p.title}
                </button>
              ))}
            </div>
          </div>
        )}
        {id === "blender" && (
          <div className="chips">
            {check("Сцена", o.scene, () => set({ ...o, scene: !o.scene }))}
            {check("Рендер", o.still, () => set({ ...o, still: !o.still }))}
            {check("Видео", o.video, () => set({ ...o, video: !o.video }))}
          </div>
        )}
        {id === "game" && (
          <div className="grid">
            {gameFields
              .filter((f) => gameValues(f, o).length)
              .map((f) => (
                <label key={f[0]}>
                  {f[1]}
                  <select
                    value={o.choices["game:" + f[0]] || ""}
                    onChange={(e) => choice("game:" + f[0], e.target.value)}
                  >
                    <option value="">Авто</option>
                    {gameValues(f, o).map((v) => (
                      <option key={v} value={v}>
                        {v.split("|")[0]}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
          </div>
        )}
        <div className="chips">
          {id !== "audit" &&
            check("Сохранять результат и этапы", o.save, () =>
              set({ ...o, save: !o.save }),
            )}
          {check(
            "Свобода действий",
            o.choices["freedom:" + id] === "free",
            () =>
              choice("freedom:" + id, o.choices["freedom:" + id] ? "" : "free"),
          )}
        </div>
        <details>
          <summary>Тонкая настройка</summary>
          <div className="chips">
            {available(id, o).map((k) => (
              <button
                key={k}
                className={selected(id, o).includes(k) ? "chosen" : ""}
                onClick={() => set(toggleModule(id, k, o))}
              >
                {features[k].label}
              </button>
            ))}
          </div>
          <div className="line">
            <label>
              Проработка
              <select
                value={o.depth}
                onChange={(e) =>
                  set({ ...o, depth: e.target.value as Options["depth"] })
                }
              >
                <option value="fast">Быстро</option>
                <option value="standard">Обычно</option>
                <option value="max">Максимум</option>
              </select>
            </label>
            <label>
              Длительность, с
              <input
                type="number"
                min="1"
                value={o.duration}
                onChange={(e) =>
                  set({ ...o, duration: Math.max(1, +e.target.value) })
                }
              />
            </label>
            <label>
              Кадров в секунду
              <input
                type="number"
                min="1"
                value={o.fps}
                onChange={(e) =>
                  set({ ...o, fps: Math.max(1, +e.target.value) })
                }
              />
            </label>
          </div>
          <label>
            Дополнительные скиллы
            <input
              value={o.extraSkills}
              onChange={(e) => set({ ...o, extraSkills: e.target.value })}
            />
          </label>
          <p>{skillsFor(id, o).join(" · ")}</p>
          <div className="chips">
            {check("Английский", en, () => lang(!en))}
            {check("Короткий промт", o.mode === "thin", () =>
              set({ ...o, mode: o.mode === "thin" ? "full" : "thin" }),
            )}
          </div>
        </details>
      </div>
      <div className="card form">
        <div className="line">
          <button className="primary" onClick={copy} disabled={!task.trim()}>
            <Copy />
            {ready
              ? "Скопировать с подключением"
              : "Скопировать без подключения"}
          </button>
          <button onClick={() => show(!preview)}>
            <Eye />
            {preview ? "Скрыть" : "Просмотр"}
          </button>
          <button onClick={() => call("open", { group: "agent" })}>
            <FolderOpen />
            ZIP для агента
          </button>
        </div>
        <p>
          Вставьте промт в новый чат и приложите архив агента.{" "}
          {ready ? "В промте будет секретный ключ." : "Мост пока не подключён."}
        </p>
        {preview && <pre>{prompt(false)}</pre>}
      </div>
    </section>
  );
}

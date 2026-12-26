import { useState } from "react";
import { call } from "./api";

type FileRow = { name: string; group: string; modified: number };
type Review = {
  jpeg: string;
  frames: {
    index: number;
    name: string;
    size: number[];
    luma: number;
    low_contrast: boolean;
    duplicate_of?: number;
    mean_rgb_delta_vs_first?: number;
    alpha?: { mean: number; center: number };
  }[];
};

export function FrameReview({
  analyze,
}: { analyze?: (jpeg: string) => void } = {}) {
  const [images, pair] = useState<string[]>([]),
    [split, slide] = useState(50);

  const [files, list] = useState<FileRow[]>(),
    [chosen, select] = useState<string[]>([]),
    [result, display] = useState<Review>(),
    [busy, wait] = useState(false),
    [error, fail] = useState(""),
    [search, filter] = useState("");
  async function load(compare = false) {
    wait(true);
    fail("");
    pair([]);
    display(undefined);
    try {
      if (compare)
        display(
          await call<Review>("review", {
            names: chosen.map((n) => "renders/" + n),
          }),
        );
      else {
        const rows = (await call<FileRow[]>("files")).filter(
          (r) => r.group === "renders" && /\.(png|jpe?g|webp)$/i.test(r.name),
        );
        list(rows);
        select((previous) =>
          previous.filter((f) => rows.some((r) => r.name === f)),
        );
      }
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  return (
    <section className="frame-review">
      <div className="controls">
        <b>Кадры из обменника</b>
        <button disabled={busy} onClick={() => load()}>
          {files ? "Обновить список" : "Выбрать кадры"}
        </button>
        {files && (
          <button
            className="primary"
            disabled={busy || !chosen.length}
            onClick={() => load(true)}
          >
            {chosen.length > 1 ? "Сравнить" : "Посмотреть"} · {chosen.length}
          </button>
        )}
        {chosen.length > 0 && (
          <button
            disabled={busy}
            onClick={() => {
              select([]);
              display(undefined);
            }}
          >
            Сбросить
          </button>
        )}
      </div>
      <p>
        Папка renders общая для всех задач. Выберите до 12 изображений в нужном
        порядке.
      </p>
      {error && <p role="alert">{error}</p>}
      {files &&
        (files.length ? (
          <>
            <input
              placeholder="Поиск по имени файла"
              aria-label="Поиск по имени файла"
              value={search}
              onChange={(e) => filter(e.target.value)}
            />
            <div className="frame-list">
              {files
                .filter((f) =>
                  f.name.toLowerCase().includes(search.toLowerCase()),
                )
                .map((f) => {
                  const i = chosen.indexOf(f.name);
                  return (
                    <button
                      key={f.name}
                      disabled={busy || (chosen.length >= 12 && i < 0)}
                      aria-pressed={i >= 0}
                      onClick={() => {
                        display(undefined);
                        select(
                          i < 0
                            ? [...chosen, f.name]
                            : chosen.filter((n) => n !== f.name),
                        );
                      }}
                    >
                      <span>{i < 0 ? "＋" : i + 1}</span>
                      <strong title={f.name}>{f.name}</strong>
                      <small>
                        {new Date(f.modified * 1000).toLocaleString("ru", {
                          day: "2-digit",
                          month: "2-digit",
                          hour: "2-digit",
                          minute: "2-digit",
                        })}
                      </small>
                    </button>
                  );
                })}
            </div>
          </>
        ) : (
          <p>Пока нет PNG, JPEG или WebP.</p>
        ))}
      {busy && <p role="status">Загружаю…</p>}
      {result && (
        <>
          <img
            alt="Выбранные кадры по порядку"
            src={"data:image/jpeg;base64," + result.jpeg}
          />
          <div className="controls">
            {analyze && (
              <button onClick={() => analyze(result.jpeg)}>
                К проверке в Haiku →
              </button>
            )}
            {chosen.length === 2 && !images.length && (
              <button
                onClick={async () => {
                  try {
                    wait(true);
                    pair(
                      await Promise.all(
                        chosen.map(
                          async (name) =>
                            (await call("preview", { name, group: "renders" }))
                              .image,
                        ),
                      ),
                    );
                  } catch (e) {
                    fail(String(e));
                  } finally {
                    wait(false);
                  }
                }}
              >
                До и после
              </button>
            )}
          </div>
          {images.length === 2 && (
            <>
              <div className="compare-view">
                <img src={images[0]} alt="Первый кадр" />
                <img
                  src={images[1]}
                  style={{ clipPath: "inset(0 0 0 " + split + "%)" }}
                  alt="Второй кадр"
                />
                <i style={{ left: split + "%" }} />
              </div>
              <input
                type="range"
                min={0}
                max={100}
                value={split}
                aria-label="Сравнить кадры"
                onChange={(e) => slide(+e.target.value)}
              />
            </>
          )}
          {result.frames.map((f) => (
            <div className="frame-info" key={f.index}>
              <b>
                {f.index} · {f.name.slice(8)}
              </b>{" "}
              · {f.size.join(" × ")} · яркость {f.luma}
              {f.duplicate_of
                ? " · копия №" + f.duplicate_of
                : f.mean_rgb_delta_vs_first != null
                  ? " · отличие от №1 " + f.mean_rgb_delta_vs_first
                  : ""}
              {f.low_contrast && " · низкий контраст"}
              {f.alpha && " · альфа в центре " + f.alpha.center}
            </div>
          ))}
          <p>
            Яркость и альфа приведены по шкале 0–255. Отличие — средняя разница
            цветов уменьшенных кадров одинакового размера. Сравнивайте один и
            тот же ракурс.
          </p>
        </>
      )}
    </section>
  );
}

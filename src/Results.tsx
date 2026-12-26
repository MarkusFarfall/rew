import { Button } from "@openuidev/react-ui/Button";
import { Check, Plus } from "lucide-react";
import { applyPreset, allowsMultiple, picked, presetList } from "./presets";
import type { Options } from "./prompts/profiles";

const blenderOptions = [
  ["scene", "Окружение", "Построить сцену вокруг модели"],
  ["still", "Рендер кадра", "Получить отдельную картинку"],
  ["video", "Видео", "Сделать облёт модели"],
] as const;
const levels = [
  ["fast", "Быстро", "Базовый результат и короткая проверка"],
  ["standard", "Обычно", "Выполнение задачи с проверкой"],
  ["max", "Максимум", "Дополнительные проходы и доработка деталей"],
] as const;

type Props = {
  id: string;
  options: Options;
  update: (next: Options) => void;
};

export function Results({ id, options, update }: Props) {
  const active = picked(id, options);
  const multi = allowsMultiple(id) || id === "blender";
  const items = presetList(id, options);
  const cards = id === "blender" ? blenderOptions.map(([key, title, detail]) => ({
    title, detail, selected: options[key], disabled: false,
    choose: () => update({ ...options, [key]: !options[key] }),
  })) : items ? items.map(item => {
    const disabled = item.modules.includes("mp4") && !options.save;
    return {
      title: item.title,
      detail: id === "game" && item.modules.includes("progress") && !options.save ? "HUD и прогресс в памяти без записи на диск" : disabled ? "Включите сохранение на диск в настройках" : item.detail,
      selected: !disabled && active.includes(item),
      disabled,
      choose: () => update(applyPreset(id, item, options)),
    };
  }) : levels.map(([depth, title, detail]) => ({
    title, detail, selected: options.depth === depth, disabled: false,
    choose: () => update({ ...options, depth }),
  }));

  const chosen = cards.filter(card => card.selected);
  return (
    <section className="outcomes">
      <h2>{id === "blender" ? "Добавить к модели" : multi ? "Результат · можно несколько" : items ? "Результат · один вариант" : "Глубина проработки"}</h2>
      {id === "unity-ui" && <p className="mode-note">«Только оформление» исключает варианты с игровой логикой.</p>}
      {id === "quests" && <p className="mode-note">«Один путь» и «С выбором» заменяют друг друга. Цепочку можно добавить к любому.</p>}
      <div className="modes">
        {cards.map(({ title, detail, selected, disabled, choose }) => (
          <Button key={title} className="mode-card" title={detail} aria-pressed={selected} disabled={disabled} onClick={choose}>
            {selected ? <Check /> : multi && <Plus />}{title}
          </Button>
        ))}
      </div>
      <p className="mode-note" aria-live="polite">
        {chosen.length ? [...new Set(chosen.map(card => card.detail))].join(" · ") :
          id === "blender" ? "Без дополнений — только модель с материалами." :
          options.modules[id]?.length ? "Свой набор модулей. Изменить его можно в настройках." :
          "Можно оставить выбор агенту или указать нужный результат."}
        {cards.some(card => card.disabled) && " Для записи MP4 включите сохранение на диск."}
      </p>
    </section>
  );
}

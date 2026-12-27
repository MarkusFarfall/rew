import { Check } from "lucide-react";
import { models, type Model } from "./nyx";
import "./model-switch.css";

type Props = { label: string; disabled?: boolean } & (
  | { local: true; value: Model | "local"; onChange: (v: Model | "local") => void }
  | { local?: false; value: Model; onChange: (v: Model) => void }
);

export function ModelSwitch(props: Props) {
  const ids = Object.keys(models) as Model[];
  const choices: (Model | "local")[] = props.local ? ["local", ...ids] : ids;
  return (
    <div className="model-switch" role="group" aria-label={props.label}>
      {choices.map(id => {
        const active = props.value === id;
        return (
          <button key={id} type="button" aria-pressed={active}
            title={id === "local" ? "Бесплатный подбор" : "За 1 млн токенов — ввод $" + models[id].input + ", вывод $" + models[id].output}
            disabled={props.disabled}
            onClick={() => {
              if (active) return;
              if (id !== "local") props.onChange(id);
              else if (props.local) props.onChange(id);
            }}>
            <Check size={14} aria-hidden="true" />
            {id === "local" ? "Без ИИ" : models[id].title}
          </button>
        );
      })}
    </div>
  );
}

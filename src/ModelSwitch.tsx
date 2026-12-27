import {useContext} from "react";
import {ApiContext, groupTitle} from "./ApiRoute";
import { Check, KeyRound } from "lucide-react";
import { models, groupFor, type Model } from "./nyx";
import "./model-switch.css";

type Props = { label: string; disabled?: boolean } & (
  | { local: true; value: Model | "local"; onChange: (v: Model | "local") => void }
  | { local?: false; value: Model; onChange: (v: Model) => void }
);

export function ModelSwitch(props: Props) {
  const api=useContext(ApiContext);
  const ids = Object.keys(models) as Model[];
  const choices: (Model | "local")[] = props.local ? ["local", ...ids] : ids;
  return (
    <div className="model-switch" role="group" aria-label={props.label}>
      {choices.map(id => {
        const active = props.value === id;
        const missing = id!=="local" && !!api?.state && !api.state.routes[id]?.length;
        return (
          <button key={id} type="button" aria-pressed={active} data-missing={missing}
            title={id === "local" ? "Бесплатный подбор" : groupTitle(groupFor(id)) + (missing?" · Подключите ключ. ":" · ") + "За 1 млн токенов — ввод $" + models[id].input + ", вывод $" + models[id].output}
            disabled={props.disabled}
            onClick={() => {
              if (missing && api) { api.open(); return; }
              if (active) return;
              if (id !== "local") props.onChange(id);
              else if (props.local) props.onChange(id);
            }}>
            {missing ? <KeyRound size={14} aria-hidden="true"/> : <Check size={14} aria-hidden="true" />}
            {id === "local" ? "Без ИИ" : models[id].title}
          </button>
        );
      })}
    </div>
  );
}

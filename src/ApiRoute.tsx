import { createContext, useContext } from "react";
import {altModel, groupFor, models, type Model} from "./nyx";

export type Group = "v2" | "v3" | "legacy";
export type ApiState = {
  slots: Record<Group, "empty" | "saved" | "session">;
  routes: Record<Model, Group[]>;
  backup: boolean;
  events: {model: Model; group: Group; state: string; retry: boolean; at: number; cost?: number | null}[];
};
export const groupTitle = (g:Group) => g === "legacy" ? "Прежний ключ" : "AUTO-" + g.toUpperCase();
export const ApiContext = createContext<{ state?:ApiState; open:()=>void } | null>(null);
export const useRoute = (model: Model | "local") => {
  const api=useContext(ApiContext);
  return model==="local" || !api ? true : !!api.state?.routes?.[model]?.length;
};

export function ApiRoute({model}:{model:Model}) {
  const api=useContext(ApiContext);
  if(!api)return null;
  const enabled=api.state?.routes?.[model]?.length;
  const alternate=altModel(model);
  const legacy=api.state?.slots?.legacy && api.state.slots.legacy!=="empty";
  return <div className="api-route" data-connected={!!enabled}>
    <span>{enabled
      ? groupTitle(groupFor(model)) + (api.state?.backup && api.state.routes[alternate]?.length ? " · резерв "+models[alternate].title : " · ключ подключён")
      : legacy ? "Сначала определите группу прежнего ключа" : "Для этой модели нужен ключ "+groupTitle(groupFor(model))}</span>
    <button type="button" onClick={api.open}>Настроить API ↗</button>
  </div>;
}

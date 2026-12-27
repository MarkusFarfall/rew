import { createContext, useContext } from "react";
import type { Model } from "./nyx";

export type Group = "v2" | "v3" | "legacy";
export type ApiState = {
  slots: Record<Group, "empty" | "saved" | "session">;
  routes: Record<Model, Group[]>;
  backup: boolean;
  prefer: Record<Model, Group>;
  events: {model: Model; group: Group; state: string; retry: boolean; at: number}[];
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
  const groups=api.state?.routes?.[model] || [];
  return <div className="api-route">
    <span>{groups.length ? groupTitle(groups[0]) + (api.state?.backup && groups.length>1 ? " · резерв "+groupTitle(groups[1]) : "") : "Подключите ключ или выберите другую модель"}</span>
    <button type="button" onClick={api.open}>Настроить API ↗</button>
  </div>;
}
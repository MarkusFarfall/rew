declare global {
  interface Window {
    __TAURI__: {
      core: { invoke: <T>(name: string, opts: unknown) => Promise<T> };
      event: {
        listen: (
          name: string,
          fn: (arg: { payload: { paths: string[] } }) => void,
        ) => Promise<() => void>;
      };
    };
  }
}
export function call<T = any>(action: string, fields: object = {}): Promise<T> {
  return window.__TAURI__.core.invoke<T>("studio", {
    query: { action, ...fields },
  }).then(value=>{
    // Older journals and agent checkpoints can store a single string instead of a list.
    if(action==="load" || action==="dialog" || action==="summary"){
      const data=(value as any)?.data;
      if(data && typeof data==="object"){
        for(const key of ["requirements","issues","files","skills"]){
          if(data[key]!=null && !Array.isArray(data[key]))data[key]=[data[key]];
        }
        if(data.plan!=null)data.plan=Array.isArray(data.plan)
          ? data.plan.filter((x:any)=>typeof x?.text==="string") : [];
      }
    }
    return value;
  });
}
export const folders: Record<string, string> = {
  "": "Общие",
  references: "Референсы",
  assets: "Ассеты",
  exports: "Экспорт",
  renders: "Рендеры",
};
export type Notify = (text: string) => void;
export type Status = {
  monitor?: import("./Alerts").Feed;
  active: boolean;
  checking: boolean;
  legacy: boolean;
  version?: string;
  started: number;
  port: number;
  address: string;
  tunnelPending?: boolean;
  path: string;
  storageError?:string;
  uv: boolean;
  babylonMode?:string;
  options: {
    babylon_mode?:"off"|"read"|"edit"; babylon_project?:string; babylon_port?:number; babylon_restore?:boolean;
    port: number;
    auto: boolean;
    tunnel: string;
    blender: number;
    unity: number;
  };
  events: { text: string; at: number }[];
  editors: Record<string, { status: string; count: number; scene?:string; connector?:boolean; saveRequest?:string; meshes?:number; ms?: number }>;
};
export const stamp = (sec: number) =>
  new Date(sec * 1000).toLocaleTimeString("ru");
export const when = (ts: number) =>
  new Date(ts / 1e6).toLocaleString("ru", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
export const names: Record<string, string> = {
  prepared:"Задание создано",
  active: "Не завершено",
  done: "Готово",
  blocked: "Пауза",
  running: "Выполняется",
  failed: "Ошибка",
  returned: "Ответ получен",
  unknown: "Проверить сцену",
};

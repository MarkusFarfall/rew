// Optional UI preferences only. Never use for credentials or project data.
function storage(key:"localStorage"|"sessionStorage"){
  return {
    getItem(name:string){
      try{return window[key].getItem(name)}catch{return null}
    },
    setItem(name:string,value:string){
      try{window[key].setItem(name,value);return true}catch{return false}
    }
  }
}
export const preferences=storage("localStorage")
export const temporary=storage("sessionStorage")

export function seenTasks():Record<string,number>{
  try {
    const raw=JSON.parse(preferences.getItem("seenTasks")||"{}")
    if(raw && typeof raw==="object" && !Array.isArray(raw))
      return Object.fromEntries(Object.entries(raw).filter((entry):entry is [string,number]=>typeof entry[1]==="number" && Number.isFinite(entry[1])))
  } catch {}
  return {}
}

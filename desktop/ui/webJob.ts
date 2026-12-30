import {call} from "./api"
export async function job(op:string,options:object){
 const {key}=await call("web",{op,...options})
 for(;;){
   await new Promise(resolve=>setTimeout(resolve,350))
   const r=await call("web",{op:"poll",key})
   if(!r.pending)return r.value
 }
}

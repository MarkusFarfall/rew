import {Component, type ReactNode} from "react";

// Do not include exception messages, project names or user input in diagnostics.
export class RecoveryBoundary extends Component<{area:string;resetKey?:string;children:ReactNode},{failed:boolean}> {
  state={failed:false}
  static getDerivedStateFromError(){return {failed:true}}
  componentDidUpdate(previous:{resetKey?:string}){
    if(this.state.failed && previous.resetKey!==this.props.resetKey)this.setState({failed:false})
  }
  componentDidCatch(error:Error){
    const kind=error instanceof TypeError?"type":error instanceof SyntaxError?"syntax":"render"
    try { sessionStorage.setItem("studio.lastUiFault",JSON.stringify({area:this.props.area,kind,at:Date.now()})) } catch {}
  }
  render(){
    if(!this.state.failed)return this.props.children
    return <div role="alert" className="card" style={{gridColumn:"1/-1",margin:24,padding:24,alignSelf:"center"}}>
      <h2>Не удалось показать раздел «{this.props.area}»</h2>
      <p>Можно открыть другой раздел или повторить загрузку. Мост перезапускать не нужно.</p>
      <button className="primary" onClick={()=>this.setState({failed:false})}>Повторить загрузку</button>
    </div>
  }
}

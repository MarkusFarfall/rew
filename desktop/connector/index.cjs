// Adapter for BabylonJS Editor 5.5.3. Use its own MCP protocol, handlers and authentication.
const fs = require("fs"), path = require("path"), crypto = require("crypto");
const base = path.join(process.resourcesPath,"app.asar","build","src","mcp");
const {MCPEndpoints} = require(path.join(base,"mcp.js"));
const {createMCPRequestListener,listenMCPServer} = require(path.join(base,"server.js"));
const {getScreenshotScene} = require(path.join(base,"play","play.js"));
exports.title = "Bridge Studio";
async function capture(scene,data,options) {
    if (getScreenshotScene(scene,options)!==scene || scene.getEngine().isWebGPU)
        return MCPEndpoints.get_screenshot(scene,data,options);
    const canvas=scene.getEngine().getRenderingCanvas();
    const w=data.width??canvas.width, h=data.height??canvas.height;
    if (![w,h].every(x=>Number.isInteger(x)&&x>0&&x<=4096) || w*h>8294400)
        throw Error("Invalid preview dimensions");
    const until=Date.now()+12000;
    while (!scene.isReady()) {
        if (Date.now()>until) throw Error("Scene still loading. Check assets and retry capture.");
        await new Promise(resolve=>setTimeout(resolve,250));
    }
    if (options.editor.layout.preview.scene!==scene || !scene.activeCamera || !canvas.width || !canvas.height)
        throw Error("Check the active scene and camera");
    const out=document.createElement("canvas");
    out.width=w; out.height=h;
    const ctx=out.getContext("2d"), scale=Math.min(w/canvas.width,h/canvas.height);
    const width=canvas.width*scale,height=canvas.height*scale;
    ctx.fillRect(0,0,w,h);
    scene.render(false,true);
    ctx.drawImage(canvas,(w-width)/2,(h-height)/2,width,height);
    return {imageBase64:out.toDataURL("image/png").split(",")[1],mimeType:"image/png"};
}
exports.main = function(editor) {
    const key=Symbol.for("studio.babylon.dispose");
    window[key]?.();
    const project=path.resolve(editor.state.projectPath);
    const dir=path.join(process.env.LOCALAPPDATA,"Bridge Studio","Babylon");
    fs.mkdirSync(dir,{recursive:true});
    const record=path.join(dir,crypto.randomUUID()+".json");
    const token=crypto.randomBytes(32).toString("hex");
    let server,closed=false;
    window[key]=function dispose(){
        closed=true;
        window.removeEventListener("unload",dispose);
        server?.close();
        server?.closeAllConnections?.();
        fs.rmSync(record,{force:true});
    };
    window.addEventListener("unload",window[key],{once:true});
    let save;
    const listener=createMCPRequestListener({token,getAction(name){
        if (!Object.hasOwn(MCPEndpoints,name)) return;
        return data=>{
            if (closed || path.resolve(editor.state.projectPath)!==project) throw Error("Project changed");
            const scene=editor.layout.preview.scene;
            if (name==="get_active_scene") {
                return Promise.resolve(MCPEndpoints.get_active_scene(scene,data,{editor})).then(info=>({
                    ...info, studioConnector:true, saveRequest:save?.status??"none"
                }));
            }
            if (name==="save_scene") {
                if (save?.status!=="pending") {
                    save={status:"pending"};
                    const current=save;
                    Promise.resolve().then(()=>MCPEndpoints.save_scene(scene,data,{editor}))
                        .then(result=>{current.status=result.saved?"saved":"declined";})
                        .catch(()=>{current.status="failed";});
                }
                return {saved:false,pending:true,message:"Awaiting user confirmation in Editor. Do not retry. Check get_active_scene.saveRequest; proceed with independent checks."};
            }
            const fn=name==="get_screenshot"?capture:MCPEndpoints[name];
            return fn(editor.layout.preview.scene,data,{editor});
        };
    }});
    listenMCPServer(listener,0).then(link=>{
        server=link.server;
        if (closed) return server.close();
        fs.writeFileSync(record,JSON.stringify({project,pid:process.pid,port:link.port,token}),{flag:"wx"});
        editor.layout.console.log("Bridge Studio connected locally");
    }).catch(err=>{
        server?.close();
        editor.layout.console.error("Bridge Studio: "+err.message);
    });
};

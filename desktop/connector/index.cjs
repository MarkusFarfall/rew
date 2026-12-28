// Adapter for BabylonJS Editor 5.5.3. Use its own MCP protocol, handlers and authentication.
const fs = require("fs"), path = require("path"), crypto = require("crypto");
const base = path.join(process.resourcesPath,"app.asar","build","src","mcp");
const {MCPEndpoints} = require(path.join(base,"mcp.js"));
const {createMCPRequestListener,listenMCPServer} = require(path.join(base,"server.js"));
const {getScreenshotScene} = require(path.join(base,"play","play.js"));
exports.title = "Bridge Studio";
async function capture(scene,data,options) {

    scene=getScreenshotScene(scene,options);
    const engine=scene.getEngine();
    const canvas=scene.getEngine().getRenderingCanvas();
    const w=data.width??canvas.width, h=data.height??canvas.height;
    if (![w,h].every(x=>Number.isInteger(x)&&x>0&&x<=4096) || w*h>8294400)
        throw Error("Invalid preview dimensions");
    const until=Date.now()+12000;
    while (!scene.isReady()) {
        if (Date.now()>until) throw Error("Scene still loading. Check assets and retry capture.");
        await new Promise(resolve=>setTimeout(resolve,250));
    }
    if (getScreenshotScene(options.editor.layout.preview.scene,options)!==scene || !scene.activeCamera || !canvas.width || !canvas.height)
        throw Error("Check the active scene and camera");
    const out=document.createElement("canvas");
    out.width=w; out.height=h;
    const ctx=out.getContext("2d"), scale=Math.min(w/canvas.width,h/canvas.height);
    const width=canvas.width*scale,height=canvas.height*scale;
    ctx.clearRect(0,0,w,h);
    if (engine.isWebGPU) engine.beginFrame();
    try { scene.render(false,true); }
    finally { if (engine.isWebGPU) engine.endFrame(); }
    ctx.drawImage(canvas,(w-width)/2,(h-height)/2,width,height);
    const pixels=ctx.getImageData(0,0,w,h).data;
    let visible=false;
    for(let i=3;i<pixels.length;i+=4) if(pixels[i]){visible=true;break;}
    if(!visible) throw Error("Empty framebuffer. Check the active camera and editor visibility.");
    return {imageBase64:out.toDataURL("image/png").split(",")[1],mimeType:"image/png"};
}
// The editor updates the tree synchronously but awaits requestAnimationFrame
// afterwards. Only bound that UI wait, never the actual script or mutations.
function backgroundOptions(editor) {
    const graph=editor.layout.graph;
    const view=Object.create(graph);
    view.refresh=(...args)=>Promise.race([
        graph.refresh(...args),
        new Promise(resolve=>require("timers").setTimeout(resolve,120))
    ]);
    const layout=Object.create(editor.layout);
    Object.defineProperty(layout,"graph",{value:view});
    const facade=Object.create(editor);
    Object.defineProperty(facade,"layout",{value:layout});
    return {editor:facade};
}
function uncluster(editor,data) {
    const container=editor.layout.preview.clusteredLightContainer;
    const lights=container.lights.filter(light=>
        (data.nodeId || data.nodeName) && (!data.nodeId || light.id===data.nodeId)
        && (!data.nodeName || light.name===data.nodeName));
    if (lights.length!==1) throw Error("Select a unique clustered light by ID");
    const light=lights[0];
    container.removeLight(light);
    editor.layout.graph.refresh();
    return {id:light.id,name:light.name,clustered:container.lights.includes(light)};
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
    function saveStatus(){
        if(!save) return "none";
        if(save.status!=="pending") return save.status;
        const entries=editor.layout.console.getEntriesSince(save.first);
        if(entries.some(entry=>entry.level==="log" && entry.message===save.expected))
            return "written_preview_pending";
        return "pending";
    }
    const listener=createMCPRequestListener({token,getAction(name){
        if (!Object.hasOwn(MCPEndpoints,name)) return;
        return data=>{
            if (closed || path.resolve(editor.state.projectPath)!==project) throw Error("Project changed");
            const scene=editor.layout.preview.scene;
            if (name==="get_active_scene") {
                return Promise.resolve(MCPEndpoints.get_active_scene(scene,data,{editor})).then(info=>({
                    ...info, studioConnector:true, webGPU:!!scene.getEngine().isWebGPU, hidden:document.hidden, saveRequest:saveStatus()
                }));
            }
            if (name==="save_scene") {
                if (save?.status!=="pending") {
                    const relative=path.relative(path.dirname(project),editor.state.lastOpenedScenePath).split(path.sep).join("/");
                    save={status:"pending",first:editor.layout.console.nextEntryId,expected:'Project "/'+relative+'" saved.'};
                    const current=save;
                    Promise.resolve().then(()=>MCPEndpoints.save_scene(scene,data,{editor}))
                        .then(result=>{current.status=result.saved?"saved":"declined";})
                        .catch(()=>{current.status="failed";});
                }
                return {saved:false,pending:true,message:"Awaiting user confirmation in Editor. Do not retry. Check get_active_scene.saveRequest; proceed with independent checks."};
            }
            if (name==="play_scene" && document.hidden) {
                return new Promise(resolve=>require("timers").setTimeout(resolve,1400)).then(()=>{
                    if(document.hidden || editor.layout.preview.scene!==scene || closed)
                        throw Error("Play not started. Show this project or enable temporary restore in Studio.");
                    return MCPEndpoints.play_scene(scene,data,{editor});
                });
            }
            if (name==="remove_light_from_clustered_container") return uncluster(editor,data);
            if (document.hidden && (name==="execute_batch" || name==="run_agent_script"))
                return MCPEndpoints[name](scene,data,backgroundOptions(editor));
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

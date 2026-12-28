// BabylonJS Editor local plugin. No HTTP listener or code execution.
const fs = require("fs"), path = require("path"), net = require("net");
const crypto = require("crypto");
exports.title = "Bridge Studio Preview";
exports.main = function(editor) {
    const key = Symbol.for("studio.preview.dispose");
    window[key]?.();
    const dir = path.join(process.env.LOCALAPPDATA, "Bridge Studio", "Preview");
    fs.mkdirSync(dir, {recursive:true});
    const id = crypto.randomBytes(24).toString("hex");
    const record = path.join(dir, id+".json");
    function run(op) {
        const scene = editor.layout.preview.scene;
        if (!scene || scene.isDisposed) throw Error("Scene not ready");
        const camera = scene.activeCamera;
        const info = {scene:editor.state.lastOpenedScenePath, camera:camera?.name,
            meshes:scene.meshes.length, hidden:document.hidden};
        if (op === "status") return info;
        if (op === "meshes") return scene.meshes.map(m=>({name:m.name, id:m.uniqueId}));
        if (op !== "capture") throw Error("Unsupported operation");
        const engine = scene.getEngine(), canvas = engine.getRenderingCanvas();
        if (!camera || !canvas?.width || !canvas.height || engine.isWebGPU || !scene.isReady())
            throw Error("Need a ready WebGL scene with an active camera");
        const out = document.createElement("canvas");
        const scale = Math.min(1,1600/Math.max(canvas.width,canvas.height));
        out.width = Math.max(1,Math.round(canvas.width*scale));
        out.height = Math.max(1,Math.round(canvas.height*scale));
        scene.render(false,true);
        out.getContext("2d").drawImage(canvas,0,0,out.width,out.height);
        return {...info,width:out.width,height:out.height,png:out.toDataURL().split(",")[1]};
    }
    const server = net.createServer(socket=>{
        socket.on("error",()=>{}).setTimeout(5000,()=>socket.destroy());
        let input="";
        function receive(chunk) {
            input+=chunk;
            if(input.length>64) return socket.destroy();
            if(!input.includes("\n")) return;
            socket.off("data",receive);
            try { socket.end(JSON.stringify({result:run(input.trim())})+"\n"); }
            catch(e) { socket.end(JSON.stringify({error:e.message})+"\n"); }
        }
        socket.on("data",receive);
    });
    server.maxConnections=4;
    server.on("error",e=>editor.layout.console.error(e.message));
    server.listen("\\\\.\\pipe\\studio-preview-"+id,()=>{
        fs.writeFileSync(record,JSON.stringify({pid:process.pid,scene:editor.state.lastOpenedScenePath}));
    });
    window[key] = function dispose() {
        window.removeEventListener("unload",dispose);
        server.close();
        fs.rmSync(record,{force:true});
    };
    window.addEventListener("unload",window[key],{once:true});
};

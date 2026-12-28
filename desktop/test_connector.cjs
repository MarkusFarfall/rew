// node --test desktop/test_connector.cjs
const test=require("node:test");
const assert=require("node:assert/strict");
const vm=require("node:vm");
const fs=require("node:fs");
const path=require("node:path");

function setup() {
    let listener, saves=0, calls=0;
    const entries=[];
    const scene={getEngine:()=>({isWebGPU:false})};
    const cluster={lights:[{name:"Lamp",id:"a"},{name:"Lamp",id:"b"}],
        removeLight(light){this.lights=this.lights.filter(l=>l!==light)}};
    const editor={state:{projectPath:path.resolve("project.bjseditor"),
        lastOpenedScenePath:path.resolve("assets/test.scene")},
        layout:{preview:{scene,clusteredLightContainer:cluster},
        console:{log(){},nextEntryId:1,getEntriesSince:()=>entries},
        graph:{refresh:()=>new Promise(()=>{})}}};
    const api={
        async run_agent_script(scene,data,opts){
            calls++;
            await opts.editor.layout.graph.refresh();
            return 42;
        },
        save_scene(){saves++;return new Promise(()=>{})},
        remove_light_from_clustered_container(){throw Error("unexpected fallback")},
        get_active_scene(){return {}},
        play_scene(){throw Error("must not run")}
    };
    const context={
        window:{addEventListener(){},removeEventListener(){}},document:{hidden:true},
        process:{resourcesPath:"lab",env:{LOCALAPPDATA:"temp"}},exports:{},
        require(id){
            if(id==="fs")return {mkdirSync(){},writeFileSync(){}};
            if(id.endsWith("mcp.js"))return {MCPEndpoints:api};
            if(id.endsWith("server.js"))return {
                createMCPRequestListener(opts){listener=opts},
                async listenMCPServer(){return {server:{},port:5000}}
            };
            if(id.endsWith("play.js"))return {};
            return require(id);
        }
    };
    vm.runInNewContext(fs.readFileSync(path.join(__dirname,"connector/index.cjs"),"utf8"),context);
    context.exports.main(editor);
    return {entries,call:(tool,args={})=>listener.getAction(tool)(args),counts:()=>[calls,saves]};
}
test("hidden script returns once despite a suspended UI frame",async()=>{
    const lab=setup();
    assert.equal(await lab.call("run_agent_script"),42);
    assert.deepEqual(lab.counts(),[1,0]);
});
test("save confirmation deduplicated and scoped to exact scene",async()=>{
    const lab=setup();
    lab.call("save_scene");lab.call("save_scene");
    lab.entries.push({level:"log",message:'Project "/assets/wrong.scene" saved.'});
    assert.equal((await lab.call("get_active_scene")).saveRequest,"pending");
    lab.entries.push({level:"log",message:'Project "/assets/test.scene" saved.'});
    assert.equal((await lab.call("get_active_scene")).saveRequest,"written_preview_pending");
    assert.deepEqual(lab.counts(),[0,1]);
});
test("duplicate lights require an id",()=>{
    const remove=args=>lab.call("remove_light_from_clustered_container",args);
    const lab=setup();
    assert.throws(()=>remove({nodeName:"Lamp"}),/unique/);
    assert.equal(remove({nodeId:"a"}).clustered,false);
    assert.equal(remove({nodeName:"Lamp"}).id,"b");
});
test("hidden Play returns actionable error before launching",async()=>{
    await assert.rejects(setup().call("play_scene"),/Play not started/);
});

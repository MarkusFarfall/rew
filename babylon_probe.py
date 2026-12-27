"""Isolated Windows experiment: Bridge /rpc -> bundled Babylon Editor stdio -> open scene.
No listener outside loopback, persistent config, chat messages, uploads or scene writes.
Run python -B babylon_probe.py [--port PORT] [--preview NEW.png] from the repo.
"""
import argparse, base64, json, os, re, secrets, subprocess, threading, time
from pathlib import Path
import bridge_proxy as bridge
import mcp

READ = ("get_active_scene", "list_scenes", "get_scene_hierarchy", "get_scene_settings",
        "get_selected_nodes", "list_materials", "list_scripts", "get_screenshot")


from babylon_editor import endpoint

def probe(port,preview):
    cmd,env=endpoint(port)
    print("Editor",env["BABYLONJS_EDITOR_MCP_URL"],flush=True)
    token=secrets.token_hex(32)
    adapter=bridge.StdioMCPServer(cmd,env,"127.0.0.1",0,token)
    class Handler(bridge.BridgeHandler):
        rpc_backends=("babylon",)
        cfg={"token":token}
        def do_POST(self):self._json(405,{})
        def _proxy(self):self._json(404,{})
        def _forward(self,backend,path,body,method,headers):
            req=json.loads(body)
            action=req.get("method")
            if action=="tools/call":
                params=req.get("params",{})
                name=params.get("name")
                expected={"width":800,"height":450} if name=="get_screenshot" else {}
                if name not in READ or params.get("arguments")!=expected:
                    return self._json(403,{})
            elif action not in ("initialize","notifications/initialized","tools/list"):
                return self._json(403,{})
            response=adapter.send(req)
            self._json(200,response or {})
    with bridge.BridgeServer(("127.0.0.1",0),Handler) as http, subprocess.Popen(cmd,
            env=env,stdout=subprocess.PIPE,stdin=subprocess.PIPE,stderr=subprocess.DEVNULL,
            creationflags=bridge.NO_WINDOW) as child:
        adapter.proc=child
        threading.Thread(target=adapter._reader,daemon=True).start()
        threading.Thread(target=http.serve_forever,daemon=True).start()
        try:
            url="http://127.0.0.1:"+str(http.server_port)
            client=mcp.MCPClient(url,token,"babylon")
            client._save_session=lambda sid:setattr(client,"session_id",sid)
            client.initialize()
            catalog=client.list_all("tools")
            print("Tools",len(catalog),[t["name"] for t in catalog],flush=True)
            try:client.rpc("tools/call",{"name":"probe_denied","arguments":{}})
            except mcp.BridgeError as exc:
                assert exc.status==403
                print("Write filter OK")
            else:raise AssertionError("unexpected pass")
            initial=None
            for name in (*READ,"get_active_scene"):
                if name=="get_screenshot" and not preview:continue
                start=time.monotonic()
                args={"width":800,"height":450} if name=="get_screenshot" else {}
                result=client.rpc("tools/call",{"name":name,"arguments":args})
                print(name,round(time.monotonic()-start,2),"s",end=" ",flush=True)
                if result.get("isError"):
                    print("editor error")
                    continue
                item=result["content"][0]
                if name=="get_screenshot":
                    raw=base64.b64decode(item["data"],validate=True)
                    assert raw.startswith(b"\x89PNG\r\n\x1a\n")
                    with preview.open("xb") as out:out.write(raw)
                    print("PNG",len(raw))
                else:
                    value=json.loads(item["text"])
                    if name=="get_active_scene":
                        if initial is not None:assert initial==value
                        initial=value
                        print(value)
                    else:
                        print(len(value) if isinstance(value,list) else list(value)[:8])
        finally:
            http.shutdown()
            if child.poll() is None:child.terminate()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int)
    parser.add_argument("--preview",type=Path)
    args=parser.parse_args()
    probe(args.port,args.preview)

import base64
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock

import babylon_ops as ops
import babylon_editor
import sessions
import work


class BabylonJobs(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.journal=work.Journal(self.root/"projects.sqlite3")
        self.run="a"*32
        self.journal.dispatch(dict(op="begin",id="a",run=self.run,spec=dict(task="Scene",history=True,mode="edit")))

    def test_import_and_cleanup(self):
        root=self.root/"Проект с пробелом"
        root.mkdir()
        (root/"project.bjseditor").touch()
        (root/"example.scene").mkdir()
        src=self.root/"машина.glb"
        src.write_bytes(b"glTF\x02\0\0\0\x10\0\0\0abcd")
        params=dict(sourcePath=str(src),bridgeProject=str(root))
        def send(name,args):
            if name=="get_active_scene":
                return dict(content=[dict(text=json.dumps(dict(path="example.scene")))])
            self.assertEqual(name,"import_asset")
            self.assertEqual(args["name"],src.name)
            self.assertNotIn("bridgeProject",args)
            self.assertFalse(Path(args["sourcePath"]).is_absolute())
            self.assertEqual((root/args["sourcePath"]).read_bytes(),src.read_bytes())
            raise TimeoutError
        with self.assertRaises(TimeoutError):
            ops.import_asset(send,params)
        self.assertFalse(list(root.glob("*.glb")))
        self.assertTrue(src.exists())
        with self.assertRaises(ops.Refused):
            ops.import_asset(send,dict(sourcePath=r"E:\test.glb"))
        (root/"example.scene").rmdir()
        with self.assertRaises(ops.Refused):
            ops.import_asset(send,params)

    def test_delete_preflight(self):
        tree=[dict(name="__root__",id="n1",children=[dict(id="n2",name="__root__",children=[])])]
        link=object.__new__(babylon_editor.Link)
        link.mode="edit"
        link.request=Mock(return_value=dict(content=[dict(text=json.dumps(tree))]))
        def call(tool,**args):
            return link.handle(dict(method="tools/call",params=dict(name=tool,arguments=args)))
        self.assertTrue(call("delete_node",nodeId="__root__")["isError"])
        self.assertTrue(call("delete_node",nodeName="__root__")["isError"])
        self.assertTrue(call("execute_batch",actions=[dict(tool="delete_node")])["isError"])
        self.assertEqual(link.request.call_count,2)
        call("delete_node",nodeId="n2")
        self.assertEqual(link.request.call_args.args[1],dict(name="delete_node",arguments=dict(nodeId="n2")))

    def test_resume_and_dedup(self):
        gate=threading.Event()
        self.addCleanup(gate.set)
        calls=[]
        def run(tool,args):
            calls.append(tool)
            gate.wait(3)
            return {"content":[{"text":"ok"}]}
        def submit(name,**extra):
            return self.journal.dispatch(dict(op="submit",id=name,run=self.run,tool="babylon.import_asset",args={"sourcePath":"x.glb"},**extra),run)
        self.assertEqual(submit("a1")["id"],"a1")
        self.assertEqual(submit("a2",fresh=True)["id"],"a1")
        gate.set()
        for _ in range(80):
            state=self.journal.dispatch(dict(op="result",id="a1",run=self.run))
            if state["status"]=="returned":
                break
            time.sleep(.02)
        self.assertEqual(state["status"],"returned")
        self.run="b"*32
        self.journal.dispatch(dict(op="resume",id="a",run=self.run))
        self.assertEqual(submit("a3")["id"],"a1")
        self.assertEqual(len(calls),1)
        self.assertEqual(self.journal.dispatch(dict(op="result",id="a1",run=self.run)),state)

    def test_memory(self):
        body=json.dumps(dict(method="tools/call",params=dict(name="write_script",arguments=dict(path="scripts/car.ts",content="private body")))).encode()
        rid=sessions.record(self.journal,self.run,"babylon",body)
        sessions.settle(self.journal,rid,b'{"result":{}}',200,True)
        memory=self.journal.dispatch(dict(op="handoff",id="a"))["handoff"]["memory"]["since_checkpoint"]["babylon"]
        self.assertEqual(memory["events"][0]["subject"],"car.ts")
        self.assertNotIn("private body",str(memory))
        self.assertFalse(memory["save_returned"])

    def test_png(self):
        png="iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
        def capture(data):
            return ops.save_image(self.root,dict(content=[dict(type="image",data=data)]))["structuredContent"]
        a,b=capture(png),capture(png)
        self.assertEqual(a["sha256"],b["sha256"])
        self.assertNotEqual(a["file"],b["file"])
        self.assertEqual((self.root/a["file"]).read_bytes(),base64.b64decode(png))
        with self.assertRaises(ops.Refused):
            capture(png[:-4])

    def test_packaged_client_import_no_replay(self):
        import os,subprocess,sys,zipfile,secrets
        from unittest.mock import patch
        import bridge_proxy as bridge
        folder=self.root/"Проект"
        folder.mkdir()
        (folder/"project.bjseditor").touch()
        (folder/"assets").mkdir()
        (folder/"assets"/"example.scene").mkdir()
        src=self.root/"car.glb"
        src.write_bytes(b"glTF\x02\0\0\0\x10\0\0\0abcd")
        client=self.root/"client"
        with zipfile.ZipFile("mcp-agent-v12.24.zip") as bundle:
            bundle.extractall(client)
        (client/".task-session.json").write_text(json.dumps(dict(id="a",run=self.run)))
        calls=[]
        link=object.__new__(babylon_editor.Link)
        link.mode="edit"
        link.adapter=Mock()
        link.adapter.proc.poll.return_value=None
        link.hello={}
        link.names={"import_asset"}
        def respond(method,params):
            if params["name"]=="get_active_scene":
                return dict(content=[dict(text=json.dumps(dict(path="assets/example.scene")))])
            self.assertEqual(params["name"],"import_asset")
            path=folder/params["arguments"]["sourcePath"]
            self.assertEqual(path.parent,folder)
            self.assertEqual(path.read_bytes(),src.read_bytes())
            calls.append(path)
            time.sleep(.12)
            return dict(content=[dict(text="assets/vehicles/car.glb")])
        link.request=respond
        class Handler(bridge.BridgeHandler):
            cfg=dict(token=secrets.token_hex(24),babylon_mode="edit")
            rpc_backends=("babylon",)
        with patch.object(bridge,"LOGS_DIR",self.root/"logs"),patch.object(babylon_editor,"_link",link),bridge.BridgeServer(("127.0.0.1",0),Handler) as server:
            server.journal=self.journal
            threading.Thread(target=server.serve_forever,daemon=True).start()
            def invoke(*args):
                res=subprocess.run([sys.executable,"-B","mcp.py",*args],cwd=client,env={**os.environ,
                    "BRIDGE_BASE_URL":"http://127.0.0.1:"+str(server.server_port),
                    "BRIDGE_TOKEN":Handler.cfg["token"],"PYTHONUTF8":"1"},capture_output=True,timeout=15)
                self.assertEqual(res.returncode,0,res.stderr.decode("utf8","replace"))
                return res.stdout
            try:
                cmd=["babylon","import",str(src),"--project",str(folder),"--folder","vehicles"]
                invoke(*cmd,"--job","veh1","--wait","0")
                self.assertIn(b"assets/vehicles/car.glb",invoke("babylon","result","veh1"))
                self.assertIn(b"assets/vehicles/car.glb",invoke(*cmd,"--job","veh2"))
                self.assertIn(b"car.glb",invoke("session","recover"))
                self.assertEqual(len(calls),1)
                self.assertFalse(calls[0].exists())
            finally:
                server.shutdown()

    def test_interrupted_write_never_replayed_implicitly(self):
        def fail(*args):
            raise TimeoutError
        query=dict(op="submit",id="load1",run=self.run,tool="babylon.reload_asset",args={"name":"car.glb"})
        self.journal.dispatch(query,fail)
        for _ in range(80):
            state=self.journal.dispatch(dict(op="result",id="load1",run=self.run))
            if state["status"]=="unknown":
                break
            time.sleep(.02)
        self.assertEqual(state["status"],"unknown")
        callback=Mock(return_value={"content":[]})
        self.assertEqual(self.journal.dispatch(dict(query,id="load2"),callback)["id"],"load1")
        callback.assert_not_called()
        other="e"*32
        self.journal.dispatch(dict(op="begin",id="other",run=other,spec=dict(task="Scene",history=True,mode="edit")))
        with self.assertRaises(ValueError):
            self.journal.dispatch(dict(op="result",id="load1",run=other))
        self.assertEqual(self.journal.dispatch(dict(query,id="load3",fresh=True),callback)["id"],"load3")
        for _ in range(80):
            if self.journal.dispatch(dict(op="result",id="load3",run=self.run))["status"]=="returned":
                break
            time.sleep(.02)
        callback.assert_called_once()

    def test_ambiguous_id_and_nested_batch(self):
        tree=[dict(name="car",id="root",children=[dict(id="root",name="wheel",children=[])])]
        with self.assertRaises(ops.Refused):
            ops.unique_node(tree,{"nodeId":"root"})
        with self.assertRaises(ops.Refused):
            ops.unique_node(tree,{"nodeName":"car"})
        request=Mock()
        with self.assertRaises(ops.Refused):
            ops.guarded(request,dict(name="execute_batch",arguments=dict(actions=[dict(tool="execute_batch")])))
        request.assert_not_called()

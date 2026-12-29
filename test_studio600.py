import json
import threading
import time
import types
from unittest.mock import Mock,patch
import sys

import coordination
import dialog
import technical
from test_critic import Base,reply,remark,connection
import agent_alerts


class Studio6(Base):
    def test_economy_is_final_only(self):
        self.prefs(mode="auto",cadence="economy")
        frame=self.renders(1)
        self.post_image(frame[0])
        self.mark(frame,review_stage="Blockout")
        self.check().assert_not_called()
        self.mark(op="finish")
        self.check().assert_called_once()
        self.summary()
        self.check().assert_not_called()

    def test_balanced_and_compare(self):
        self.prefs(mode="auto",cadence="balanced",compare=True)
        a,b=self.renders(2)
        self.mark([a])
        self.check().assert_not_called()
        self.mark([a],review_stage="Blockout")
        self.check(Mock(return_value=reply(new=[dict(remark(),severity="critical")])))
        issue=self.summary()["remarks"][0]
        self.assertEqual(issue["severity"],"critical")
        progress=[dict(id=issue["id"],state="verify")]
        self.mark([b],review_stage="Finish",review_pairs={b:a},critic_progress=progress)
        self.assertEqual(self.open_remarks()[0]["phase"],"verify")
        sent=self.check()
        self.assertIn("предыдущий результат",self.sent_text(sent))
        self.assertEqual(len(self.images(sent)),2)

    def test_no_comparison_if_old_bytes_changed(self):
        self.prefs(mode="auto",compare=True)
        a,b=self.renders(2)
        self.mark([a])
        self.check()
        self.mark([b],review_pairs={b:a})
        self.png(a,(48,32))
        sent=self.check()
        self.assertEqual(len(self.images(sent)),1)

    def test_job_owner_resume(self):
        event=threading.Event()
        self.addCleanup(event.set)
        def execute(tool,args):
            event.wait(2)
            return {"content":[]}
        handler=Mock(side_effect=execute)
        q=dict(op="submit",id="first",run=self.run_id,tool="unity.execute_code",args={})
        self.journal.dispatch(q,handler)
        self.start("other","b"*32)
        self.assertEqual(self.journal.dispatch(dict(op="jobs",run="b"*32)),[])
        with self.assertRaises(ValueError):
            self.journal.dispatch(dict(op="result",id="first",run="b"*32))
        run="c"*32
        resumed=self.journal.dispatch(dict(op="resume",id="room",run=run))
        delta=resumed["handoff"]["memory"]["since_checkpoint"]
        self.assertEqual(delta["jobs"][0]["id"],"first")
        self.journal.dispatch(dict(q,run=run),handler)
        event.set()
        for _ in range(100):
            result=self.journal.dispatch(dict(op="result",id="first",run=run))
            if result["status"]=="returned":break
            time.sleep(.01)
        self.assertEqual(result["status"],"returned")
        handler.assert_called_once()

    def test_approval_and_render_wait(self):
        agent=agent_alerts.Monitor()
        agent.database=self.db
        agent.signal("resume","room",self.run_id,now=1)
        self.mark(self.renders(1))
        agent.tick(1000)
        self.assertEqual(agent.runs["room"]["activity"],"review")
        self.assertFalse(agent.runs["room"]["warning"])
        self.check()
        agent.signal("request_finish","room",self.run_id,now=1010)
        agent.tick(2000)
        self.assertFalse(agent.runs["room"]["warning"])

    def test_binding_and_guard(self):
        self.start("other","b"*32)
        target=r"D:\Работы\test.blend"
        prefs=dict(backend="blender",port=8000,target=target)
        dialog.studio(self.db,dict(id="room",binding=prefs))
        with self.assertRaisesRegex(ValueError,"порт|Порт"):
            dialog.studio(self.db,dict(id="other",binding=prefs))
        with self.assertRaisesRegex(ValueError,"reserved"):
            coordination.route(self.db,"b"*32,"blender","http://127.0.0.1:8000")
        msg=dict(method="tools/call",params=dict(name="execute_blender_code",arguments=dict(code="changed=True")))
        code=json.loads(coordination.protect(json.dumps(msg),"blender",target))["params"]["arguments"]["code"]
        data=types.SimpleNamespace(filepath=target)
        namespace={}
        with patch.dict(sys.modules,bpy=types.SimpleNamespace(data=data)):
            exec(code,namespace)
            self.assertTrue(namespace.pop("changed"))
            data.filepath="other.blend"
            with self.assertRaises(RuntimeError):exec(code,namespace)
            self.assertNotIn("changed",namespace)
        dialog.studio(self.db,dict(id="room",binding=dict(prefs,port=0)))
        self.assertEqual(coordination.route(self.db,"b"*32,"blender","http://127.0.0.1:8000")[1],"")

    def test_verification_checks_second_editor_if_first_unreachable(self):
        compile(technical.BLENDER,"audit.py","exec")
        ws=Mock(clients={"blender":None,"unity":None})
        ws.blender_code.side_effect=TimeoutError()
        with self.assertRaisesRegex(ValueError,"blender.scene"):
            technical.verify(ws,"",lambda r:True)
        self.assertEqual(ws.call.call_count,2)

    def test_delta_excludes_other_tasks(self):
        self.mark()
        with connection(self.db) as db:
            db.execute("CREATE TABLE file_observations(task,path,bytes,modified)")
            for task in ("room","other"):
                db.execute("INSERT INTO file_observations VALUES(?,?,?,?)",(task,task+".jpg",200,time.time_ns()))
        delta=self.journal.dispatch(dict(op="handoff",id="room"))["handoff"]["memory"]["since_checkpoint"]
        self.assertEqual(delta["images"],1)
        self.assertEqual(delta["files"][0]["path"],"room.jpg")

    def test_report_no_repeat_and_local_path_redaction(self):
        from companion import Companion
        send=Mock(return_value=reply())
        ai=Companion(self.db,lambda:"fake",lambda:[],send)
        ai.activity=lambda:{"runs":[dict(task="room",activity="",busy=False,warning="quiet")]}
        ai.handle(dict(id="room",mode="save",priority=r"check C:\private\secret.blend",limit=1,auto=False))
        ai.tick()
        send.assert_not_called()
        ai.handle(dict(id="room",mode="save",priority=r"check C:\private\secret.blend",limit=1,auto=False,autoReport=True))
        ai.tick()
        for _ in range(100):
            if not ai.pending:break
            time.sleep(.02)
        ai.tick()
        send.assert_called_once()
        self.assertNotIn("private",str(send.call_args))
        self.assertEqual(ai.handle(dict(id="room"))["history"][0]["kind"],"report")

    def test_bridge_http_serialization(self):
        import bridge_proxy,mcp,http.server,concurrent.futures
        overlap=[]
        headers=[]
        running=threading.Lock()
        class Editor(http.server.BaseHTTPRequestHandler):
            def log_message(self,*a): pass
            def do_POST(self):
                headers.append(self.headers.get("Authorization"))
                call=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if running.locked():overlap.append(True)
                with running: time.sleep(.1)
                out=json.dumps(dict(id=call["id"],result={"content":[]})).encode()
                self.send_response(200)
                self.send_header("Content-Length",str(len(out)))
                self.end_headers()
                self.wfile.write(out)
        class Proxy(bridge_proxy.BridgeHandler):
            cfg={"token":"test-only","blender_url":"http://127.0.0.1:8000"}
        upstream=http.server.ThreadingHTTPServer(("127.0.0.1",0),Editor)
        proxy=bridge_proxy.BridgeServer(("127.0.0.1",0),Proxy)
        proxy.journal=self.journal
        for server in (upstream,proxy):
            threading.Thread(target=server.serve_forever,daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        dialog.studio(self.db,dict(id="room",binding=dict(backend="blender",port=upstream.server_port)))
        def call(n):
            client=mcp.MCPClient(f"http://127.0.0.1:{proxy.server_port}","test-only","blender")
            client.run_id=self.run_id
            client.ready=True
            return client.rpc("tools/call",dict(name="get_scene_info",arguments={}))
        with patch.object(bridge_proxy,"log"),concurrent.futures.ThreadPoolExecutor(2) as pool:
            list(pool.map(call,[1,2]))
        self.assertFalse(overlap)
        self.assertEqual(headers,[None,None])
        # The HTTP client may receive the last byte just before the receipt commits.
        for _ in range(100):
            delta=self.journal.dispatch(dict(op="handoff",id="room"))["handoff"]["memory"]["since_checkpoint"]
            if not delta["statuses"].get("running"):break
            time.sleep(.01)
        self.assertEqual(delta["statuses"],{"returned":2})

    def test_task_export_scoping(self):
        import output_policy
        folders=output_policy.outputs(self.root,"room",True)["task_folders"]
        path=folders["exports"]+"/copy.blend"
        (self.root/"exchange"/path).write_bytes(b"test")
        with self.assertRaises(ValueError):output_policy.deliver(self.root,"other",path)
        self.assertTrue(output_policy.deliver(self.root,"room",path)["path"].endswith("copy.blend"))

    def test_broken_json_after_complete_views(self):
        frames=self.renders(6)
        self.mark(frames)
        payload='{"views":[{"frame":1,"seen":"complete"},{"frame":2,"seen":"complete"},{"frame":3'
        self.check(Mock(return_value=dict(content=[dict(type="text",text=payload)],usage={})))
        history=self.panel()["history"][0]
        self.assertEqual(history["state"],"error")
        self.assertEqual(len(history["retryNames"]),6)
        self.assertEqual(self.summary()["remarks"],[])
        self.check().assert_not_called()
        self.panel(check=True,retry=history["id"])
        self.assertEqual(history["retryCalls"],3)
        self.assertEqual(self.check().call_count,3)

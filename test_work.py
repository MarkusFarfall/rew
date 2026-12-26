import tempfile,unittest,threading,time,json,sqlite3
from pathlib import Path
import work,bridge_proxy,mcp


class TestWork(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"projects.sqlite3"
        self.store=work.Journal(self.path)
        self.data=dict(state="active",task="ship",verified="hull",next="deck")

    def test_revision(self):
        q=dict(op="save",id="boat",rev=0,data=self.data)
        self.assertEqual(self.store.dispatch(q),{"rev":1})
        store=work.Journal(self.path)
        self.assertEqual(store.dispatch(q),{"rev":1})
        with self.assertRaises(ValueError):
            store.dispatch(dict(q,data=dict(self.data,next="mast")))
        store.dispatch(dict(q,rev=1,data=dict(self.data,next="mast")))
        self.assertEqual(store.dispatch(dict(op="load",id="boat",rev=1))["data"],self.data)
        self.assertEqual(store.dispatch(dict(op="projects"))[0]["rev"],2)

    def test_restart(self):
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO jobs VALUES('a','unity','x','y',1,'running','null')")
        db.close()
        self.assertEqual(work.Journal(self.path).dispatch(dict(op="result",id="a"))["status"],"unknown")

    def test_http(self):
        calls=[]
        class Handler(bridge_proxy.BridgeHandler):
            cfg={"token":"test-secret-123"}
            def _forward(self,backend,path,body,method,headers):
                data=json.loads(body)
                result={}
                if data["method"]=="tools/call":
                    calls.append(data["params"])
                    time.sleep(.15)
                    result=dict(structuredContent=dict(success=False))
                self._json(200,dict(id=data.get("id"),result=result))
        server=bridge_proxy.BridgeServer(("127.0.0.1",0),Handler)
        server.journal=self.store
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        def request(q,token=Handler.cfg["token"]):
            return work.request("http://127.0.0.1:"+str(server.server_port),token,q,mcp.NoRedirect)
        with self.assertRaisesRegex(ValueError,"401"):
            request({"op":"projects"},"bad")
        with self.assertRaisesRegex(ValueError,"credentials"):
            request(dict(op="save",data=Handler.cfg))
        q=dict(op="submit",id="job1",tool="unity.manage_scene",args={"action":"get_active"})
        self.assertEqual(request(q)["status"],"running")
        request(q)
        with self.assertRaisesRegex(ValueError,"another"):
            request(dict(q,args={}))
        for _ in range(60):
            res=request(dict(op="result",id="job1"))
            if res["status"]!="running":
                break
            time.sleep(.05)
        self.assertEqual(res["status"],"failed",res)
        self.assertEqual(len(calls),1)


if __name__=="__main__":
    unittest.main()

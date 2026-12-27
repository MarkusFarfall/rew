import tempfile,unittest,time,json
from pathlib import Path
from unittest.mock import Mock
from desktop.companion import Companion,connection
import pipeline,work,unity_delivery

class Studio5(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.path=self.root/"project.db"
        self.journal=work.Journal(self.path)
        self.spec=dict(task="пример\nMCP-CONNECT SECRET",mode="create",history=True,save=True)
        self.journal.dispatch(dict(op="begin",id="room",spec=self.spec,run="1"*32))
        self.send=Mock(return_value={"content":[dict(type="text",text="Проверь дверь")],"usage":dict(input_tokens=1000,output_tokens=200)})
        self.ai=Companion(self.path,lambda:"fake",lambda:["unity-urp"],self.send)
    def query(self,**kw):
        return self.ai.handle(dict(id="room",**kw))
    def wait(self):
        for i in range(100):
            if not self.ai.pending:return self.query()
            time.sleep(.02)
        self.fail("thread stalled")
    def test_model_and_rates(self):
        from desktop.companion import HAIKU,GLM,chat_payload,check_client,UnsupportedClient
        with self.assertRaises(UnsupportedClient):check_client("当前客户端不支持")
        self.assertEqual(self.query()["settings"]["model"],HAIKU)
        with self.assertRaises(ValueError):self.query(mode="model",model="unknown")
        expected=0
        for model,cost in [(GLM,250),(HAIKU,200)]:
            self.query(mode="model",model=model)
            self.query(mode="ask",kind="ask",question="test")
            state=self.wait()
            expected+=cost
            self.assertEqual(state["settings"]["spent"],expected)
            self.assertEqual(state["history"][0]["model"],model)
            self.assertEqual(self.send.call_args.args[1]["model"],model)
        data=chat_payload(dict(model=GLM,system="s",messages=[dict(content="test")],max_tokens=10))
        self.assertEqual(data["messages"][1]["content"],[dict(type="text",text="test")])
        self.assertEqual(data["model"],GLM)

    def test_obsolete_preference(self):
        self.query()
        with connection(self.path) as db:
            db.execute("UPDATE companion SET model='glm-5.4',auto=1,spent=327")
        self.ai=Companion(self.path,lambda:"fake",lambda:[],self.send)
        self.ai.tick()
        self.assertEqual(self.query()["settings"]["spent"],327)
        self.assertFalse(self.query()["settings"]["auto"])
        self.send.assert_not_called()
    def test_rejected_model_no_charge(self):
        from urllib.error import HTTPError
        self.send.side_effect=HTTPError("",404,"",{},None)
        self.query(mode="ask",kind="summary")
        state=self.wait()
        self.assertEqual(state["settings"]["spent"],0)
        self.assertIn("404",state["error"])
        self.send.assert_called_once()

    def test_isolation(self):
        self.query()
        self.ai.tick()
        self.send.assert_not_called()
        self.query(mode="save",priority="first",limit=.01,auto=True)
        self.ai.tick()
        res=self.wait()
        self.assertEqual(res["settings"]["spent"],200)
        self.assertNotIn("SECRET",str(self.send.call_args))
        self.ai.tick()
        self.send.assert_called_once()
        self.query(mode="ask",kind="ask",question="private?")
        self.wait()
        hand=self.journal.dispatch(dict(op="handoff",id="room"))["handoff"]
        self.assertNotIn("private?",str(hand))
        self.assertEqual(hand["memory"]["priority"],"first")
        self.assertIn("Проверь",str(hand))
    def test_disable(self):
        self.query(mode="save",priority="",limit=.05,auto=True)
        self.ai.disable_auto()
        self.ai.tick()
        self.send.assert_not_called()
        self.assertFalse(self.query()["settings"]["auto"])
    def test_budget(self):
        self.query(mode="save",priority="",limit=0,auto=False)
        with self.assertRaises(ValueError):self.query(mode="ask",kind="summary")
        self.send.assert_not_called()
    def test_failure(self):
        self.send.side_effect=TimeoutError()
        self.query(mode="save",priority="",limit=.05,auto=True)
        self.ai.tick()
        state=self.wait()
        self.assertTrue(state["error"])
        self.assertGreater(state["settings"]["spent"],0)
        self.assertFalse(state["settings"]["auto"])
        self.ai.tick()
        self.send.assert_called_once()
    def test_visual(self):
        with self.assertRaises(ValueError):self.query(mode="ask",kind="visual")
        self.query(mode="ask",kind="visual",jpeg="/9j/imaginary")
        self.wait()
        self.assertIn("/9j/",str(self.send.call_args))
        self.query(mode="ask",kind="summary")
        self.wait()
        self.assertNotIn("/9j/",str(self.send.call_args))
    def test_recovery(self):
        script=self.root/"spec.json"
        script.write_text(json.dumps(pipeline.EXAMPLE))
        fn=Mock(side_effect=[None,ValueError("502")])
        with self.assertRaisesRegex(ValueError,"502"):pipeline.run(["run",str(script)],fn,self.root,"a")
        with self.assertRaisesRegex(ValueError,"Uncertain"):pipeline.run(["resume",str(script)],fn,self.root,"a")
        self.assertEqual(fn.call_count,2)
        with self.assertRaises(ValueError):pipeline.run(["resume",str(script)],fn,self.root,"b")
    def test_readonly(self):
        script=self.root/"reads.json"
        script.write_text(json.dumps(dict(id="a",steps=[["project","inspect"],["unity","check"]])))
        fn=Mock(side_effect=[None,ValueError("502"),None])
        with self.assertRaisesRegex(ValueError,"502"):pipeline.run(["run",str(script)],fn,self.root,"a")
        pipeline.run(["resume",str(script)],fn,self.root,"a")
        pipeline.run(["resume",str(script)],fn,self.root,"a")
        self.assertEqual(fn.call_count,3)
    def test_restore(self):
        script=self.root/"restore.json"
        row=dict(backup="a"*32,before="b"*64,original="c"*64,asset="Assets/A.cs")
        script.write_text(json.dumps(row))
        ws=Mock()
        unity_delivery.run(ws,["restore",str(script)],None,None,lambda *_:dict(result="ok"),None)
        self.assertIn("hash(dst)",ws.call.call_args.args[1]["code"])
        script.write_text(json.dumps(dict(row,asset="Assets/../Bad.cs")))
        with self.assertRaises(ValueError):unity_delivery.run(ws,["restore",str(script)],None,None,None,None)
    def test_console(self):
        for errors in ([{}],None,"bad"):
            with self.assertRaises(ValueError):pipeline.clean(Mock(),lambda *_:errors,None)
        pipeline.clean(Mock(),lambda *_:[],None)


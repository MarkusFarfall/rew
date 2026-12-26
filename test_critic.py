import sys,unittest,tempfile,json,time
from pathlib import Path
from unittest.mock import patch,Mock
import sessions,work
sys.path.insert(0,str(Path(__file__).parent/"desktop"))
import critic

class Review(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.db=self.root/"project.db"
        self.journal=work.Journal(self.db)
        self.run_id="a"*32
        self.journal.dispatch(dict(op="begin",id="room",spec=dict(mode="edit",history=True,task="Check doors"),run=self.run_id))
        p=patch.object(sessions,"STUDIO_APPROVAL",True)
        p.start()
        self.addCleanup(p.stop)
        self.setup()
    def setup(self,**kw):
        prefs=dict(critic.DEFAULT,mode="all")
        prefs.update(kw)
        critic.panel(self.db,dict(id="room",prefs=prefs))
    def mark(self,n,op="mark",**extra):
        data=dict(verified="test",next="verify",review_stage="door")
        data.update(extra)
        return self.journal.dispatch(dict(id="room",op=op,run=self.run_id,rev=n,data=data))
    def result(self,n):
        return self.journal.dispatch(dict(id="room",op="summary",critic_rev=n))
    def test_rounds(self):
        ask=Mock(return_value=dict(content=[dict(type="text",text="FIX\nCheck clipping")],usage=dict(input_tokens=100,output_tokens=20)))
        self.mark(2)
        critic.review(self.db,self.root,lambda:"fake",ask)
        self.assertEqual(self.result(3)["state"],"fix")
        ask.return_value=dict(content=[dict(type="text",text="PASS\nOK")])
        self.mark(3)
        critic.review(self.db,self.root,lambda:"fake",ask)
        self.assertEqual(self.result(4)["state"],"pass")
        self.assertEqual(self.mark(4)["critic"]["state"],"limit")
        self.assertEqual(ask.call_count,2)
    def test_finish(self):
        first=self.mark(2,"finish")
        self.assertNotIn("close_request",first["data"])
        critic.review(self.db,self.root,lambda:"")
        self.assertEqual(self.result(3)["state"],"skip")
        final=self.mark(3,"finish",review_complete=True)
        self.assertEqual(final["data"]["close_request"],"finish")
        self.assertEqual(final["data"]["state"],"active")
    def test_budget(self):
        self.setup(budget=1)
        self.mark(2)
        send=Mock()
        critic.review(self.db,self.root,lambda:"fake",send)
        self.assertEqual(self.result(3)["state"],"skip")
        send.assert_not_called()
    def test_timeout(self):
        self.setup(wait=15)
        local=self.root/"session"
        local.write_text(json.dumps(dict(id="room",run=self.run_id,rev=2)))
        def fail(q):
            if q.get("critic_rev"):raise TimeoutError()
            return self.journal.dispatch(q)
        with patch("time.sleep"):
            sessions.cli(["mark","-"],local,fail,lambda _:dict(verified="checked",next="doors"))
        self.assertEqual(json.loads(local.read_text())["rev"],3)
        self.assertEqual(self.mark(3)["data"]["state"],"active")
    def test_off(self):
        self.setup(mode="off")
        self.assertNotIn("critic",self.mark(2))
    def test_error(self):
        self.mark(2)
        critic.review(self.db,self.root,lambda:"fake",Mock(side_effect=TimeoutError()))
        self.assertEqual(self.result(3)["state"],"error")
        self.assertEqual(self.mark(3)["data"]["state"],"active")


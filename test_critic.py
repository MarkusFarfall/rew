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

    def _make_png(self, rel, color=(120, 60, 40)):
        from PIL import Image
        target = self.root / "exchange" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (64, 48), color).save(target, "PNG")
        return target

    def test_auto_frames_and_user_ref(self):
        # Put a user reference image in spec.files and an agent preview + recent render
        self._make_png("references/ref.png", (20, 200, 20))
        self._make_png("preview1.png", (200, 20, 20))
        self._make_png("renders/shot2.png", (20, 20, 200))
        self.journal.dispatch(dict(
            op="begin", id="vis",
            spec=dict(mode="edit", history=True, task="Build chair", files=["references/ref.png"]),
            run="b" * 32,
        ))
        critic.panel(self.db, dict(id="vis", prefs=dict(critic.DEFAULT, mode="all", images=True, auto_send=True)))
        # Agent posts a preview image in dialog
        self.journal.dispatch(dict(op="post", id="vis", run="b" * 32, kind="image", text="preview1.png", nonce="1" * 24))
        # Also mark checkpoint with no explicit review_frames
        self.journal.dispatch(dict(op="mark", id="vis", run="b" * 32, rev=2, data=dict(verified="done", next="check")))
        # Review pending jobs (first one is image-triggered, deduped with mark? No, run while image job pending)
        ask = Mock(return_value=dict(content=[dict(type="text", text="FIX\nКадр 1: ножка висит")], usage=dict(input_tokens=100, output_tokens=20)))
        critic.review(self.db, self.root, lambda: "fake", ask)
        self.assertEqual(ask.call_count, 1)
        sent_blocks = ask.call_args[0][1]["messages"][0]["content"]
        self.assertEqual(sent_blocks[1]["type"], "image")
        self.assertIn("preview1.png", sent_blocks[0]["text"])
        self.assertIn("renders/shot2.png", sent_blocks[0]["text"])
        self.assertIn("references/ref.png", sent_blocks[0]["text"])
        items = critic.panel(self.db, dict(id="vis"))["items"]
        reviewed = next(x for x in items if x["state"] == "fix")
        self.assertTrue(reviewed["sent"])
        self.assertEqual(set(reviewed["frames"]), {"preview1.png", "renders/shot2.png", "references/ref.png"})

    def test_auto_send_blocks_finish_until_replied(self):
        self._make_png("renders/out.png", (180, 90, 30))
        self.mark(2, review_frames=["renders/out.png"])
        ask = Mock(return_value=dict(content=[dict(type="text", text="FIX\nИсправь щель у двери")], usage=dict(input_tokens=80, output_tokens=20)))
        critic.review(self.db, self.root, lambda: "fake", ask)
        # Auto-sent remark must be in agent's inbox and block finish
        inbox_items = self.journal.dispatch(dict(op="inbox", id="room", run=self.run_id))
        self.assertEqual(len(inbox_items), 1)
        self.assertEqual(inbox_items[0]["kind"], "change")
        self.assertIn("Исправь щель у двери", inbox_items[0]["text"])
        with self.assertRaises(ValueError):
            self.mark(3, "finish", review_complete=True)

    def test_missing_photo_unknown_asks_agent(self):
        self.mark(2)
        ask = Mock(return_value=dict(content=[dict(type="text", text="UNKNOWN\nПришлите рендер двери")], usage=dict(input_tokens=80, output_tokens=20)))
        critic.review(self.db, self.root, lambda: "fake", ask)
        prompt_text = ask.call_args[0][1]["messages"][0]["content"][0]["text"]
        self.assertIn("НЕ оценивай внешний вид вслепую", prompt_text)
        inbox_items = self.journal.dispatch(dict(op="inbox", id="room", run=self.run_id))
        self.assertEqual(len(inbox_items), 1)
        self.assertIn("пришли скриншот", inbox_items[0]["text"])

    def test_image_post_queues_and_deduplicates_burst(self):
        self._make_png("a.png", (10, 10, 10))
        self._make_png("b.png", (20, 20, 20))
        self.journal.dispatch(dict(op="post", id="room", run=self.run_id, kind="image", text="a.png", nonce="a" * 24))
        self.journal.dispatch(dict(op="post", id="room", run=self.run_id, kind="image", text="b.png", nonce="b" * 24))
        items = critic.panel(self.db, dict(id="room"))["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["stage"], "Превью")
        self.assertEqual(items[0]["state"], "pending")

    def test_manual_send_id_delivers_existing_critique(self):
        self.setup(auto_send=False)
        self.mark(2)
        ask = Mock(return_value=dict(content=[dict(type="text", text="PASS\nВыглядит хорошо")], usage=dict(input_tokens=50, output_tokens=10)))
        critic.review(self.db, self.root, lambda: "fake", ask)
        items = critic.panel(self.db, dict(id="room"))["items"]
        self.assertFalse(items[0]["sent"])
        cid = items[0]["id"]
        updated = critic.panel(self.db, dict(id="room", send_id=cid))["items"]
        self.assertTrue(updated[0]["sent"])
        inbox_items = self.journal.dispatch(dict(op="inbox", id="room", run=self.run_id))
        self.assertEqual(len(inbox_items), 1)
        self.assertIn("Выглядит хорошо", inbox_items[0]["text"])


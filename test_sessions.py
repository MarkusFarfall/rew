import json, tempfile, unittest
from pathlib import Path
import sessions, work


class Sessions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "history.db"
        self.db = work.Journal(self.path)
        self.spec = dict(task="plane and scene", history=True, mode="create", save=True)
        self.progress = dict(verified="plane", next="scene", files=["plane.blend"])

    def send(self, op, **kw):
        return self.db.dispatch(dict(op=op, id="plane", **kw))

    def test_studio_decision(self):
        import dialog
        from unittest.mock import patch
        with patch.object(sessions,"STUDIO_APPROVAL",True):
            self.send("begin",spec=self.spec,run="a"*32)
            report=self.send("block",run="a"*32,rev=2,data=self.progress,decision="approve")
            self.assertEqual(report["data"]["state"],"active")
            with self.assertRaises(ValueError):
                dialog.studio(self.path,dict(id="plane",rev=2,decision="approve"))
            dialog.studio(self.path,dict(id="plane",rev=3,decision="keep"))
            self.assertNotIn("close_request",self.send("summary")["data"])
            self.send("finish",run="a"*32,rev=3,data=self.progress)
            dialog.studio(self.path,dict(id="plane",kind="message",text="Wait",nonce="3"*24))
            with self.assertRaises(ValueError):
                dialog.studio(self.path,dict(id="plane",rev=4,decision="approve"))

    def test_dialog(self):
        import dialog
        self.send("begin",spec=self.spec,run="a"*32)
        post=dict(id="plane",kind="change",text="paint black",nonce="1"*24)
        dialog.studio(self.path,post)
        dialog.studio(self.path,post)
        self.db=work.Journal(self.path)
        self.assertEqual(len(self.send("inbox",run="a"*32)),1)
        with self.assertRaises(ValueError):
            self.send("finish",run="a"*32,rev=2,data=self.progress)
        self.send("resume",run="b"*32)
        item=self.send("inbox",run="b"*32)[0]
        reply=dict(kind="reply",parent=item["id"],text="done",nonce="2"*24)
        with self.assertRaises(ValueError):
            self.send("post",run="a"*32,**reply)
        self.send("post",run="b"*32,**reply)
        self.send("post",run="b"*32,**reply)
        self.assertEqual(len(dialog.studio(self.path,dict(id="plane"))["messages"]),2)
        self.assertFalse(self.send("inbox",run="b"*32))
        self.send("finish",run="b"*32,rev=3,data=self.progress)
        with self.assertRaises(ValueError):
            dialog.studio(self.path,dict(post,nonce="3"*24))

    def test_recovery_report(self):
        import dialog
        from desktop.services import diagnostics
        self.send("begin",spec=self.spec,run="a"*32)
        self.send("mark",run="a"*32,rev=2,data=self.progress,update="mark1")
        dialog.studio(self.path,dict(id="plane",kind="change",text="add trees",nonce="1"*24))
        self.send("post",run="a"*32,kind="reply",text="will do",nonce="2"*24,parent=1)
        receipt=sessions.record(self.db,"a"*32,"unity",b'{"method":"tools/call","params":{"name":"execute_code","arguments":{"code":"PRIVATE"}}}')
        sessions.settle(self.db,receipt,b'{"error":{"message":"CS1234 PRIVATE"}}',200,True)
        report=diagnostics(self.path,"plane")
        self.assertNotIn("PRIVATE",json.dumps(report))
        self.assertEqual(report["calls"][0]["reason"],"CS1234")
        for letter in "bc":
            data=self.send("resume",run=letter*32)["handoff"]
            self.assertEqual(data["conversation"][0]["body"],"add trees")
            self.assertEqual(data["activity_since_checkpoint"][0]["calls"],1)

    def test_interruption(self):
        self.send("prepare", spec=self.spec)
        self.assertEqual(self.send("summary")["data"]["state"], "prepared")
        self.send("resume", run="a" * 32)
        cmd = json.dumps(
            dict(
                method="tools/call",
                params=dict(name="execute_blender_code", arguments=dict(code="SECRET")),
            )
        ).encode()
        receipt = sessions.record(self.db, "a" * 32, "blender", cmd)
        self.assertTrue(receipt)
        self.db = work.Journal(self.path)
        data = self.send("resume", run="b" * 32)
        self.assertEqual(data["recent_calls"][0]["status"], "unknown")
        self.assertNotIn("SECRET", json.dumps(data))
        with self.assertRaises(ValueError):
            sessions.record(self.db, "a" * 32, "blender", cmd)
        with self.assertRaises(ValueError):
            self.send("mark", run="a" * 32, rev=3, data=self.progress)
        self.send("mark", run="b" * 32, rev=3, data=self.progress, update="x")
        self.send("mark", run="b" * 32, rev=3, data=self.progress, update="x")
        self.send(
            "finish",
            run="b" * 32,
            rev=4,
            data=dict(self.progress, verified="all", next="none"),
        )
        self.assertEqual(self.send("summary")["rev"], 5)
        with self.assertRaises(ValueError):
            self.send("resume", run="c" * 32)
        self.db.dispatch(
            dict(
                id="film",
                op="begin",
                spec=dict(self.spec, task="film", source=dict(id="plane", rev=5)),
                run="d" * 32,
            )
        )
        self.assertEqual(self.send("load", rev=5)["data"]["task"], self.spec["task"])

    def test_read_only(self):
        for spec in (dict(self.spec, history=False), dict(self.spec, mode="audit")):
            with self.assertRaises(ValueError):
                self.send("prepare", spec=spec)
        self.assertIsNone(sessions.record(self.db, None, "unity", b""))
        self.assertEqual(self.db.dispatch(dict(op="projects")), [])

    def test_binding_and_failed(self):
        self.send("begin", spec=self.spec, run="a" * 32)
        receipt = sessions.record(
            self.db,
            "a" * 32,
            "unity",
            b'{"method":"tools/call","params":{"name":"manage_scene"}}',
        )
        sessions.settle(
            self.db,
            receipt,
            b'{"result":{"structuredContent":{"success":false}}}',
            200,
            True,
        )
        self.assertEqual(self.send("summary")["recent_calls"][0]["status"], "failed")
        self.send("block", run="a" * 32, rev=2, data=self.progress)
        self.assertEqual(self.send("resume", run="b" * 32)["data"]["next"], "scene")
        with self.assertRaises(ValueError):
            self.send("prepare", spec=dict(self.spec, task="new"))

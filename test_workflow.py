import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

import mcp
import sessions
import work
import workflow
from desktop import services


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.journal = work.Journal(self.root / "test.db")
        self.spec = dict(task="test", mode="edit", history=True)
        self.run_id = "1" * 32
        self.send("begin", run=self.run_id, spec=self.spec)

    def send(self, op, **kw):
        return self.journal.dispatch(dict(op=op, id="demo", **kw))

    def test_error_in_text(self):
        msg = {
            "content": [dict(type="text", text="Error executing code: KeyError: BSDF")]
        }
        self.assertTrue(mcp.tool_failed(msg))
        self.assertFalse(
            mcp.tool_failed({"content": [dict(type="text", text="loaded Error.txt")]})
        )
        self.assertTrue(
            mcp.tool_failed({"content": [dict(type="text", text='{"success":false}')]})
        )
        body = json.dumps(
            dict(method="tools/call", params={"name": "execute_blender_code"})
        ).encode()
        receipt = sessions.record(self.journal, self.run_id, "blender", body)
        sessions.settle(
            self.journal, receipt, json.dumps({"result": msg}).encode(), 200, True
        )
        d = services.diagnostics(self.journal.path, "demo")
        self.assertEqual(d["calls"][0]["reason"], "KeyError")
        self.assertEqual(d["since"]["failed"], 1)
        self.send(
            "mark",
            run=self.run_id,
            rev=2,
            update="a" * 24,
            data=dict(verified="checked", next="repair"),
        )
        self.assertEqual(
            services.diagnostics(self.journal.path, "demo")["since"]["calls"], 0
        )

    def test_handoff_does_not_change_revision(self):
        a = self.send("handoff")
        b = self.send("handoff")
        self.assertEqual(a["rev"], b["rev"])
        self.assertNotIn("run", a)
        self.assertIn("conversation", a["handoff"])

    def test_source_bundle(self):
        p = self.root / "step.py"
        p.write_text("print(1)")
        workflow.archive(self.root / "scripts.zip", [str(p)])
        with zipfile.ZipFile(self.root / "scripts.zip") as z:
            self.assertEqual(z.namelist(), ["step.py"])
        p.write_text("api_key='placeholder'")
        with self.assertRaises(ValueError):
            workflow.archive(self.root / "bad.zip", [str(p)])

    def test_pull(self):
        for f in [
            "../bad.cs",
            "Assets/../secret.cs",
            "Assets/Project/a.env",
            "Assets/x.cs:bad.cs",
        ]:
            with self.assertRaises(ValueError):
                workflow.pull_code([f], "target")
        self.assertIn("CreateNew", workflow.pull_code(["Assets/A.cs"], "target"))

    def test_ready_polls_without_writes(self):
        ws = Mock()
        ws.client.return_value.rpc.side_effect = [
            dict(
                contents=[
                    dict(
                        text=json.dumps(dict(data=dict(advice=dict(ready_for_tools=x))))
                    )
                ]
            )
            for x in (False, True)
        ]
        with patch.object(workflow.time, "sleep"):
            workflow.ready(ws, 20, mcp.tool_failed)
        self.assertEqual(ws.client.return_value.rpc.call_count, 2)
        ws.call.assert_not_called()

    def test_scope_and_size(self):
        ws = Mock()
        with self.assertRaises(ValueError):
            workflow.run(
                ws, "unity", "blender", ["audit"], print, mcp.tool_failed, None
            )
        p = self.root / "test.cs"
        p.write_text("x" * 50001)
        with self.assertRaises(ValueError):
            workflow.run(
                ws, "unity", "unity", ["run", str(p)], print, mcp.tool_failed, None
            )
        ws.call.assert_not_called()

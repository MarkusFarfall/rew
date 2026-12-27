import unittest
from unittest.mock import Mock
import babylon_editor as editor


class BabylonAccess(unittest.TestCase):
    def setUp(self):
        self.link = object.__new__(editor.Link)
        self.link.mode = "read"
        self.link.request = Mock(return_value={"tools": [
            {"name":"get_active_scene"}, {"name":"execute_batch"}, {"name":"unknown"}
        ]})

    def test_filter_and_enforce(self):
        tools = self.link.handle({"method":"tools/list"})
        self.assertEqual(tools["tools"], [{"name":"get_active_scene"}])
        self.link.request.reset_mock()
        for name in ("execute_batch","save_scene","run_agent_script","unknown"):
            with self.assertRaises(PermissionError):
                self.link.handle({"method":"tools/call","params":{"name":name}})
        with self.assertRaises(PermissionError):
            self.link.handle({"method":"resources/read"})
        self.link.request.assert_not_called()

    def test_edit_only_once(self):
        self.link.mode = "edit"
        self.link.request.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.link.handle({"method":"tools/call","params":{"name":"save_scene"}})
        self.link.request.assert_called_once()

    def test_off_does_not_start_editor(self):
        handler = Mock(cfg={})
        editor.forward(handler,b"{}")
        self.assertEqual(handler._json.call_args.args[0],403)

    def test_private_diagnostics(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from unittest.mock import patch
        import json
        self.link.names=editor.READ
        self.link.adapter=Mock()
        self.link.adapter.proc.poll.return_value=None
        handler=Mock(cfg={"babylon_mode":"read"},headers={},observer=None)
        with TemporaryDirectory() as tmp, patch.object(editor.bridge,"LOGS_DIR",Path(tmp)), patch.object(editor,"_link",self.link):
            log=Path(tmp)/"babylon.jsonl"
            log.write_bytes(b" "*2097152)
            editor.forward(handler,json.dumps(dict(method="tools/call",params=dict(name="secret-name",arguments=dict(code="private-body")))).encode())
            text=log.read_text()
            self.assertNotIn("private-body",text)
            self.assertNotIn("secret-name",text)
            self.assertTrue((Path(tmp)/"babylon.previous.jsonl").exists())
            row=json.loads(text.splitlines()[-1])
            self.assertEqual((row["http"],row["outcome"]),(403,"denied"))

"""Offline regression tests. No editor or real bridge credentials required."""
import base64
import io
import json
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch, Mock
from contextlib import redirect_stdout
import mcp


class ClientTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        state = patch.multiple(mcp, ENV_PATH=self.root/".env", CACHE_PATH=self.root/"tools",
                               SESSIONS_PATH=self.root/"sessions")
        state.start()
        self.addCleanup(state.stop)
        self.client = mcp.MCPClient("http://localhost", "fake", "blender")
        self.client.ready = True

    def test_no_replay(self):
        for status in (0, 400, 401, 404, 502, 524):
            self.client.ready = True
            with patch.object(self.client, "_send", side_effect=mcp.BridgeError("fail",status)) as send:
                with self.assertRaisesRegex(mcp.BridgeError,"not retried"):
                    self.client.rpc("tools/call")
                send.assert_called_once()

    def test_recover_read(self):
        responses = [mcp.BridgeError("expired",404), {"result":{}}, None, {"result":{"tools":[]}}]
        with patch.object(self.client,"_send",side_effect=responses):
            self.assertEqual(self.client.list_all("tools"), [])

    def test_sse(self):
        raw = 'data: {"id": 3,\r\ndata: "result":{"value":true}}\r\n\r\ndata: {"id":8,"result":{}}\n\n'
        self.assertTrue(mcp.parse_body(raw,3)["result"]["value"])
        with self.assertRaises(mcp.BridgeError):
            mcp.parse_body(raw,4)

    def test_pagination(self):
        page = {"tools":[{"name":"one"}],"nextCursor":"p2"}
        with patch.object(self.client,"rpc",side_effect=[page,{"tools":[{"name":"two"}]}]) as rpc:
            self.assertEqual(len(self.client.list_all("tools")),2)
            rpc.assert_called_with("tools/list",{"cursor":"p2"})
        with patch.object(self.client,"rpc",return_value=page):
            with self.assertRaises(mcp.BridgeError):
                self.client.list_all("tools")

    def test_editor_scope(self):
        ws = mcp.Workspace("", "")
        with patch.object(ws,"tools",return_value=[{"name":"get_scene_info"}]) as tools:
            ws.resolve("blender.get_scene_info")
            tools.assert_called_once_with("blender",False)

    def test_invalid_connect(self):
        with patch.object(mcp,"verify_connection") as verify:
            with self.assertRaises(SystemExit):
                mcp.connect(["unrelated text"])
            verify.assert_not_called()
        with patch.object(mcp,"http_get",side_effect=[({},'{"version":"6.0"}'),({},'{"ok":false}')]):
            with self.assertRaises(mcp.BridgeError):
                mcp.connect(["MCP-CONNECT http://localhost#"+"x"*20])
            self.assertFalse(mcp.ENV_PATH.exists())

    def test_serial_and_preflight(self):
        ws = Mock()
        ws.call.return_value={"isError":True}
        with patch.object(mcp,"Workspace",return_value=ws), patch.object(mcp,"load_env",return_value=("local","fake")),redirect_stdout(io.StringIO()):
            with self.assertRaises(mcp.BridgeError):
                mcp.run("batch",['[{"tool":"read"},null]'])
            ws.call.assert_not_called()
            with patch.object(sys,"stdin",io.StringIO('[{"tool":"one"},{"tool":"two"}]')):
                with self.assertRaises(SystemExit):
                    mcp.run("batch",["--serial","-"])
            ws.call.assert_called_once()

    def test_editor_failure(self):
        with redirect_stdout(io.StringIO()):
            self.assertFalse(mcp.show({"isError":False,"structuredContent":{"success":False}}))
            self.assertTrue(mcp.show({"isError":False,"structuredContent":{"success":True}}))

    def test_memory_qc(self):
        stub = b'parse=lambda argv: type("Args",(),{"physics":None})()\nIntent=lambda *a: None\nclass Audit:\n def __init__(self,*a): pass\n def run(self): return {"summary":{"FAIL":0},"findings":[]}'
        code=mcp.QC_RUNNER.format(script=base64.b64encode(zlib.compress(stub)).decode(),
                                  intent="",has_intent=False,budget="10",simulate="off",report=False)
        bpy=Mock()
        bpy.context.scene.frame_current=1
        bpy.context.scene.frame_subframe=0
        with patch.dict(sys.modules,{"bpy":bpy}),patch("builtins.open",side_effect=AssertionError),redirect_stdout(io.StringIO()) as out:
            exec(code,{})
            self.assertIn("QC SUMMARY",out.getvalue())


if __name__=="__main__":
    unittest.main()

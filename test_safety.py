import unittest
from unittest.mock import Mock
import json,io,contextlib
import safety,mcp,qa_checks

class Guard(unittest.TestCase):
    def test_codes(self):
        self.assertEqual(safety.mutation("unity",dict(name="execute_code",arguments=dict(code="button.enabled = false;"))),"edit")
        self.assertIsNone(safety.mutation("unity",dict(name="execute_code",arguments=dict(code=qa_checks.CODE["unity"]))))
        self.assertEqual(safety.mutation("blender",dict(name="execute_blender_code",arguments=dict(code="bpy.data.objects.remove(x)"))),"destructive")
        self.assertIsNone(safety.mutation("blender",dict(name="execute_blender_code",arguments=dict(code="print(bpy.context.scene.name)"))))
        with self.assertRaises(ValueError): safety.program("unity",dict(task="../bad"),False)

    def test_no_replay(self):
        c=mcp.MCPClient("http://localhost","fake","blender")
        c.run_id="a"*32
        c.safety=dict(backup=True,task="room",project="C:/room",engine="blender")
        c._rpc=Mock(side_effect=[OSError(),{"content":[]},OSError(),OSError()])
        params=dict(name="execute_blender_code",arguments=dict(code="bpy.data.objects.remove(obj)"))
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(c.rpc("tools/call",params),{"content":[]})
        self.assertEqual(sum(q.args[1]==params for q in c._rpc.call_args_list),1)
        self.assertEqual(c._rpc.call_count,4)

    def test_disabled(self):
        c=mcp.MCPClient("http://localhost","fake","unity")
        c._rpc=Mock(return_value={"content":[]})
        c.rpc("tools/call",dict(name="manage_gameobject",arguments=dict(action="delete")))
        c._rpc.assert_called_once()

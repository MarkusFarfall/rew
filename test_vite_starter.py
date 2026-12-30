import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import web_project as web
import web_runtime as runtime


class ViteStarter(unittest.TestCase):
    def test_partial_install_and_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws=Path(tmp).resolve()
            project=web.desktop(ws,dict(op="vite"))
            root=Path(project["root"])
            self.assertIn("vite",project["stack"])
            self.assertTrue(runtime.standard_build(root))
            original=(root/"main.js").read_bytes()
            for op in ("develop","bundle"):
                with self.assertRaises(ValueError):
                    web.desktop(ws,dict(op=op,root=str(root)))
            def simulate(args,folder,*rest):
                self.assertNotEqual(folder,root)
                (folder/"node_modules").mkdir()
                return dict(ok=False,diagnosis="interrupted")
            with patch.object(runtime,"npm_cli",return_value="npm"),patch.object(runtime,"node",return_value="node"),patch.object(runtime,"once",simulate),patch.object(runtime,"launch") as launch:
                with self.assertRaisesRegex(ValueError,"interrupted"):
                    web.desktop(ws,dict(op="develop",root=str(root),trusted=True))
                launch.assert_not_called()
                self.assertFalse((root/"node_modules").exists())
                self.assertEqual((root/"main.js").read_bytes(),original)
                self.assertEqual(list(root.parent.iterdir()),[root])
            (root/"package.json").write_text(json.dumps({"scripts":{"build":"vite build && echo nope"}}))
            self.assertFalse(runtime.standard_build(root))

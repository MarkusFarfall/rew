import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import unity_delivery as delivery
import workflow


class Delivery(unittest.TestCase):
    def test_large_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = []
            for name in ("Polish.cs", "Doors.cs"):
                path = root / name
                path.write_text("//" + "x" * 80000)
                rows.append(dict(local=str(path), asset="Assets/Test/" + name, before="new"))
            manifest = root / "files.json"
            manifest.write_text(json.dumps(rows))
            ws = Mock()
            import exchange
            upload = Mock(side_effect=lambda path:"D:/exchange/"+exchange.digest(path)+".zip")
            delivery.run(ws, ["push", str(manifest)], lambda: "D:/exchange", upload,
                         lambda *_: {"result": "ok"}, None)
            upload.assert_called_once()
            ws.call.assert_called_once()
            code = ws.call.call_args.args[1]["code"]
            self.assertLess(len(code), 5000)
            self.assertIn("D:/exchange/", code)
            for invalid in ("Assets/../Polish.cs", "Assets/Test/Polish.exe", "C:/Polish.cs"):
                with self.assertRaises(ValueError):
                    delivery.manifest([dict(rows[0], asset=invalid)])
            with self.assertRaises(ValueError):
                delivery.manifest([rows[0], rows[0]])

    def test_restart(self):
        with self.assertRaisesRegex(ValueError, "Scene mismatch"):
            delivery.run(Mock(), ["guard","Assets/Room.unity"], None, None,
                         lambda *_: {"result":"D:/Project/Assets||False"},None)
        self.assertIn("report.json",workflow.file_probe(["Assets/Test/report.json"]))


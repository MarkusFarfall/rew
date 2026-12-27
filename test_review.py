from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch, Mock

import bridge_proxy as proxy
import exchange
import frame_review
import mcp
import workflow

try:
    from PIL import Image
except ImportError:
    Image = None


@unittest.skipUnless(Image, "Requires the Studio Pillow dependency")
class Review(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        exchange.prepare(self.root)
        for i, col in enumerate([(255, 255, 255, 255), (0, 0, 0, 0)]):
            Image.new("RGBA", (64, 40), col).save(self.root / f"renders/{i}.png")

    def test_compare(self):
        result = frame_review.review(
            self.root, ["renders/0.png", "renders/1.png", "renders/0.png"]
        )
        a, b, c = result["frames"]
        self.assertEqual(a["alpha"]["mean"], 255)
        self.assertEqual(b["alpha"]["center"], 0)
        self.assertGreater(b["mean_rgb_delta_vs_first"], 100)
        self.assertEqual(c["duplicate_of"], 1)
        self.assertTrue(a["low_contrast"])

    def test_bad_path(self):
        for path in [
            "../0.png",
            "/0.png",
            "renders/../0.png",
            "a/b.png",
            "renders\\0.png",
            "CON.jpg",
        ]:
            with self.assertRaises(ValueError):
                frame_review.review(self.root, [path])
        with self.assertRaises(ValueError):
            frame_review.review(self.root, ["renders/0.png"] * 13)

    def test_transient_tunnel_and_remote_glob(self):
        import urllib.error
        with patch("urllib.request.build_opener") as opener, patch("time.sleep"):
            with self.assertRaisesRegex(ValueError, "wildcards"):
                exchange.transfer("http://localhost", "test", ["review", "out.jpg", "renders/*.jpg"], mcp.NoRedirect)
            opener.assert_not_called()
            reply = unittest.mock.MagicMock()
            reply.__enter__.return_value.read.return_value = b'{"files":[],"total":0}'
            opener.return_value.open.side_effect = [
                urllib.error.HTTPError("http://localhost", 530, "Tunnel", {}, io.BytesIO()), reply]
            with redirect_stdout(io.StringIO()):
                exchange.resilient_transfer("http://localhost", "test", ["list"], mcp.NoRedirect)
            self.assertEqual(opener.return_value.open.call_count, 2)

    def test_end_to_end(self):
        class Handler(proxy.BridgeHandler):
            cfg = {"token": "test-only"}

        with (
            patch.object(proxy, "EXCHANGE", self.root),
            proxy.BridgeServer(("127.0.0.1", 0), Handler) as server,
        ):
            threading.Thread(target=server.serve_forever, daemon=True).start()
            dest = self.root / "local" / "review" / "sheet.jpg"

            def review():
                stream = io.StringIO()
                with redirect_stdout(stream):
                    exchange.transfer(
                        "http://127.0.0.1:" + str(server.server_port),
                        "test-only",
                        ["review", str(dest), "renders/0.png", "renders/1.png"],
                        mcp.NoRedirect,
                    )
                return json.loads(stream.getvalue())

            try:
                self.assertEqual(review(), review())
                with Image.open(dest) as im:
                    self.assertEqual(im.format, "JPEG")
                dest.write_bytes(b"edited")
                fresh = Path(review()["sheet"])
                self.assertNotEqual(fresh, dest)
                self.assertEqual(fresh, Path(review()["sheet"]))
                with Image.open(fresh) as im:
                    self.assertEqual(im.format, "JPEG")
                self.assertEqual(dest.read_bytes(), b"edited")
            finally:
                server.shutdown()


class Menu(unittest.TestCase):
    def execute(self, after="34:101", errors=None):
        def answer(data):
            return {"structuredContent": {"success": True, "data": data}}

        self.ws = Mock()
        self.ws.call.side_effect = [
            answer({"result": "34:100"}),
            answer([]),
            answer(None),
            answer({"result": after}),
            answer(errors or []),
        ]
        self.stream = io.StringIO()
        with (
            patch.object(workflow, "ready"),
            patch.object(workflow.time, "monotonic", side_effect=[0, 20]),
            redirect_stdout(self.stream),
        ):
            try:
                workflow.build_once(
                    self.ws, "Project/Build", ["Assets/Test.unity"], mcp.tool_failed
                )
            finally:
                self.assertEqual(
                    sum(
                        call.args[0] == "unity.execute_menu_item"
                        for call in self.ws.call.call_args_list
                    ),
                    1,
                )

    def test_build(self):
        self.execute()
        self.assertIn(
            "Assets/Test.unity",
            json.loads(self.stream.getvalue().splitlines()[-1])["updated"],
        )

    def test_unchanged(self):
        with self.assertRaises(SystemExit):
            self.execute("34:100")

    def test_errors(self):
        with self.assertRaises(SystemExit):
            self.execute(errors=["error"])

    def test_no_retry(self):
        with self.assertRaisesRegex(ValueError, "uncertain"):
            self.execute("invalid")

    def test_validation(self):
        with self.assertRaises(ValueError):
            workflow.file_probe(["Assets/../Bad.unity"])
        with self.assertRaises(ValueError):
            workflow.camera_code(["Main Camera"] * 2, ["a", "b"])
        self.assertIn("finally", workflow.camera_code(["Main Camera"], ["x.jpg"]))


class ObjectAndTestWorkflows(unittest.TestCase):
    def test_selectors(self):
        import object_review

        for query in (
            {"limit": 13},
            {"offset": -1},
            {"ids": ["1"]},
            {"yaw": float("nan")},
            {"unknown": True},
        ):
            with self.assertRaises(ValueError):
                object_review.script(query, "test")
        code = object_review.script({"match": 'door"\n', "ids": [3, -9]}, "test")
        self.assertIn("new int[]{3,-9}", code)
        self.assertIn("finally", code)

    def test_existing_job_only(self):
        for state, summary, error in [
            ("running", {}, ValueError),
            ("completed", {"passed": 0}, ValueError),
            ("succeeded", {"passed": 3, "failed": 1}, SystemExit),
            ("succeeded", {"passed": 3, "failed": 0}, None),
        ]:
            ws = Mock()
            ws.call.return_value = {
                "structuredContent": {
                    "data": {"status": state, "result": {"summary": summary}}
                }
            }
            args = (
                ws,
                None,
                "unity",
                ["test-result", "example"],
                bool,
                lambda _: False,
                None,
            )
            if error:
                with self.assertRaises(error):
                    workflow.run(*args)
            else:
                workflow.run(*args)
            ws.call.assert_called_once_with(
                "unity.get_test_job",
                {"job_id": "example", "wait_timeout": 30, "include_failed_tests": True},
            )

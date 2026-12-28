import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import bridge_proxy as b


URL = "https://example-test.trycloudflare.com"


class QuickTunnelTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "CONNECT.txt"
        for key, value in dict(CONNECT_PATH=self.path, STOPPING=threading.Event(), log=Mock()).items():
            p = patch.object(b, key, value)
            p.start()
            self.addCleanup(p.stop)

    @patch("urllib.request.build_opener")
    def test_health(self, build):
        self.assertFalse(b.quick_health(URL + "#secret"))
        build.assert_not_called()
        response = build.return_value.open.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = json.dumps(dict(ok=True, version=b.BRIDGE_VERSION)).encode()
        self.assertTrue(b.quick_health(URL))
        req = build.return_value.open.call_args.args[0]
        self.assertEqual(req.full_url, URL + "/health")
        self.assertFalse(req.has_header("Authorization"))
        response.read.return_value = b"<html>"
        self.assertFalse(b.quick_health(URL))
        build.return_value.open.side_effect = TimeoutError()
        self.assertFalse(b.quick_health(URL))

    def test_check_never_rotates_or_withdraws_address(self):
        proc, cancel = Mock(), Mock()
        proc.poll.return_value = None
        cancel.is_set.return_value = False
        cancel.wait.side_effect = [False, False, False, True]
        self.path.write_text("MCP-CONNECT " + URL + "#test")
        with patch.object(b, "quick_health", side_effect=[False, True, False, True]):
            b.watch_quick_tunnel(proc, URL, cancel)
        self.assertTrue(self.path.exists())
        self.assertEqual(b.log.call_count, 4)
        proc.terminate.assert_not_called()

    def test_address_available_before_health_check(self):
        proc = Mock()
        proc.poll.return_value = None
        observed = threading.Event()
        reads = iter([URL.encode(), b""])

        def read():
            line = next(reads)
            if not line:
                self.assertTrue(observed.wait(2))
                b.STOPPING.set()
            return line

        def check(url):
            if published.call_count == 1:
                observed.set()
            return False

        proc.stdout.readline.side_effect = read
        with patch.multiple(b, LOGS_DIR=self.path.parent, CHILDREN=[]), patch.object(
            b, "tunnel_command", return_value=["fake"]
        ), patch.object(b.subprocess, "Popen", return_value=proc), patch.object(
            b, "publish"
        ) as published, patch.object(b, "quick_health", side_effect=check):
            cfg = {"tunnel": "cloudflared"}
            b.run_tunnel(cfg)
            published.assert_called_once_with(cfg, URL, False)
            proc.terminate.assert_not_called()

    def test_unrelated_address(self):
        self.path.write_text("MCP-CONNECT https://other.trycloudflare.com#test")
        b.clear_quick_connection(URL)
        self.assertTrue(self.path.exists())

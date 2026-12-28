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

    def run_checks(self, checks, times):
        proc, cancel = Mock(), Mock()
        proc.poll.return_value = None
        cancel.is_set.return_value = False
        seen = []

        def wait(delay):
            seen.append(self.path.exists())
            return len(seen) == len(checks)

        cancel.wait.side_effect = wait
        with patch.object(b, "quick_health", side_effect=checks), patch.object(
            b, "publish", side_effect=lambda *args: self.path.write_text("MCP-CONNECT " + URL + "#test")
        ), patch.object(b.time, "monotonic", side_effect=times):
            b.watch_quick_tunnel({}, proc, URL, cancel, True)
        return seen, proc

    def test_recovery(self):
        seen, proc = self.run_checks([False, True, False, True], [0, 1])
        self.assertEqual(seen, [False, True, False, True])
        proc.terminate.assert_not_called()

    def test_initial_failure(self):
        seen, proc = self.run_checks([False], [0, 121])
        self.assertEqual(seen, [])
        proc.terminate.assert_called_once()

    def test_unrelated_address(self):
        self.path.write_text("MCP-CONNECT https://other.trycloudflare.com#test")
        b.clear_quick_connection(URL)
        self.assertTrue(self.path.exists())

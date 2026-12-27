import io
import socket
import ssl
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent/"desktop"))
import nyx_network as net
import companion


class Network(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr,net.context,"windows",False)

    def test_catalog_fallback_post_once(self):
        with patch.object(net.os,"name","nt"), patch.object(net,"fetch",side_effect=[
            TimeoutError(),b'{"data":[{"id":"glm-5.3-flash"}]}',TimeoutError()
        ]) as fetch:
            self.assertEqual(net.models("fixture"),{companion.GLM})
            with self.assertRaises(TimeoutError):
                companion.request("fixture",dict(model=companion.GLM,system="test",messages=[dict(content="test")],max_tokens=30))
            self.assertEqual([c.args[3] for c in fetch.call_args_list],[False,True,True])
            self.assertEqual([c.args[0].get_method() for c in fetch.call_args_list],["GET","GET","POST"])

    def test_no_auth_in_diagnostics(self):
        err=urllib.error.HTTPError(net.CATALOG,401,"",{},io.BytesIO())
        with patch.object(net,"fetch",side_effect=err) as fetch:
            self.assertIn("401",net.diagnose()["report"])
            for call in fetch.call_args_list:
                self.assertFalse(call.args[0].has_header("Authorization"))
            fetch.reset_mock()
            with self.assertRaisesRegex(net.CatalogError,"401"):
                net.models("fixture")
            self.assertEqual(fetch.call_count,1)

    def test_errors_do_not_echo_secrets(self):
        for cls,hint in [(socket.gaierror,"DNS"),(ssl.SSLError,"TLS"),(TimeoutError,"Время")]:
            with patch.object(net,"fetch",side_effect=urllib.error.URLError(cls("secret-fixture"))):
                with self.assertRaises(net.CatalogError) as ctx:
                    net.models("secret-fixture")
                self.assertIn(hint,str(ctx.exception))
                self.assertNotIn("secret-fixture",str(ctx.exception))

    def test_redirects_not_followed(self):
        self.assertIsNone(net.Strict().redirect_request(None,None,302,None,None,"https://other.invalid/"))

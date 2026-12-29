import os, threading, tempfile, urllib.request, unittest
from unittest.mock import patch
from pathlib import Path
import bridge_proxy as proxy, exchange, mcp


class TransferTest(unittest.TestCase):
    def test_list_returns_a_single_document(self):
        from contextlib import redirect_stdout
        from unittest.mock import patch
        import io,json
        def page(entries):
            response=io.BytesIO(json.dumps(dict(files=entries,total=3)).encode())
            return response
        with patch("urllib.request.build_opener") as opener,redirect_stdout(io.StringIO()) as out:
            opener.return_value.open.side_effect=[page(["a","b"]),page(["c"])]
            exchange.transfer("http://localhost","test-key",["list"],mcp.NoRedirect)
        self.assertEqual(json.loads(out.getvalue())["files"],["a","b","c"])

    def test_resume(self):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, MCP_BRIDGE_HOME=td):
            root = Path(td)
            override = patch.object(proxy, "EXCHANGE", root / "exchange")
            override.start()
            self.addCleanup(override.stop)
            class Handler(proxy.BridgeHandler):
                cfg = {"token": "test-key"}
            with proxy.BridgeServer(("127.0.0.1", 0), Handler) as server:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                url = "http://127.0.0.1:" + str(server.server_port)
                def run(*args, token="test-key"):
                    exchange.transfer(url, token, list(map(str,args)), mcp.NoRedirect)
                try:
                    src = root / "asset.bin"
                    src.write_bytes(os.urandom(129 * 1024**2 + 17))
                    name = exchange.digest(src) + ".bin"
                    dest = root / "out.bin"
                    with self.assertRaisesRegex(ValueError, "401"):
                        run("get", name, dest, token="wrong")
                    with self.assertRaisesRegex(ValueError, "400"):
                        run("get", "../asset.bin", dest)
                    from contextlib import redirect_stdout
                    import io
                    exchange.prepare(proxy.EXCHANGE)
                    note = proxy.EXCHANGE / "Notes 1.md"
                    note.write_text("checkpoint 5")
                    exchange.prepare(proxy.EXCHANGE)
                    with redirect_stdout(io.StringIO()) as output:
                        run("folder")
                        run("list")
                        run("view", note.name)
                    self.assertIn("checkpoint 5", output.getvalue())
                    self.assertIn(note.name, output.getvalue())
                    self.assertIn(str(proxy.EXCHANGE), output.getvalue())
                    original = urllib.request.OpenerDirector.open
                    seen = []
                    def interrupt(self, req, **kw):
                        if req.get_header("X-action") in ("put", "read"):
                            seen.append(int(req.get_header("X-offset")))
                            if len(seen) == 4:
                                raise ConnectionResetError()
                        return original(self, req, **kw)
                    for args in [("put", src), ("get", name, dest)]:
                        seen.clear()
                        with patch.object(urllib.request.OpenerDirector, "open", interrupt):
                            with self.assertRaises(ConnectionResetError):
                                run(*args)
                            run(*args)
                            self.assertEqual(seen[4], 3 * exchange.CHUNK)
                    self.assertEqual(exchange.digest(src), exchange.digest(dest))
                    with patch.object(urllib.request.OpenerDirector,"open",interrupt):
                        seen.clear()
                        run("get",name,dest)
                        self.assertEqual(seen,[])
                    dest.write_bytes(b"edited")
                    with self.assertRaisesRegex(ValueError,"differs"):
                        run("get",name,dest)
                    self.assertEqual(dest.read_bytes(),b"edited")
                    image=root/"frame.jpg"
                    image.write_bytes(b"old")
                    run("get",note.name,image)
                    self.assertEqual(image.read_bytes(),b"old")
                    self.assertEqual((root/("frame-"+exchange.digest(note)[:12]+".jpg")).read_bytes(),note.read_bytes())
                finally:
                    server.shutdown()


if __name__ == "__main__":
    unittest.main()

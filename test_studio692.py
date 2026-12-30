"""Regression tests for journal cleanup, client session identity and activity warnings."""
import io
import json
import sqlite3
import tempfile
import unittest
import urllib.error
from contextlib import closing, redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

import mcp
import sessions
import work
from desktop import trace_feed


class Continuity(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / "session.json"

    def test_repair_and_reuse(self):
        path = self.root / "history.db"
        journal = work.Journal(path)
        run = 'a'*32
        journal.dispatch(dict(op="begin", id="a", run=run,
                              spec=dict(task="inspect", history=True, mode="edit", engine="blender")))
        def record():
            return sessions.record(journal, run, "blender", json.dumps(dict(
                method="tools/call", params=dict(name="execute_blender_code",
                arguments=dict(code="obj.location.x = 1")))).encode())
        with closing(sqlite3.connect(path)) as db:
            with db:
                db.execute("insert into studio_events values(1,'blender','snapshot','copy','other.blend')")
            journal = work.Journal(path)
            self.assertEqual(record(), 1)
            with db:
                db.execute("insert into receipts values(2,?,'blender.get_scene_info',1,'returned',2)", (run,))
                db.execute("insert into studio_events values(2,'blender','snapshot','copy','bad.blend')")
                db.execute("insert into receipts values(3,?,'blender.execute_blender_code',1,'returned',2)", (run,))
                db.execute("insert into technical_receipts values(3,'blender',null)")
                db.execute("insert into studio_events values(3,'blender','snapshot','copy','wrong.blend')")
            work.Journal(path)
            self.assertEqual(db.execute("select receipt,kind from studio_events").fetchall(), [(1,"edit")])
            with db:
                db.execute("delete from receipts where id=1")
            self.assertEqual(db.execute("select count(*) from studio_events").fetchone()[0], 0)

    def test_brief_scope_and_explicit_detach(self):
        def send(q):
            return dict(rev=1, run=q["run"], data=dict(spec=dict(engine="blender")))
        with redirect_stdout(io.StringIO()):
            sessions.cli(["resume","mouse","--brief"], self.path, send, None)
        self.assertEqual(json.loads(self.path.read_text())["engine"],"blender")
        with self.assertRaisesRegex(ValueError,"--detach"):
            sessions.cli(["off"], self.path, None, None)
        with patch.object(mcp, "RUN_PATH", self.path), patch.object(mcp, "load_env",return_value=("base","key")), \
                patch.object(mcp,"Workspace",side_effect=RuntimeError("workspace")) as ws:
            for args, expected in [([], "blender"), (["--backend","unity"], "unity")]:
                with self.assertRaisesRegex(RuntimeError,"workspace"):
                    mcp.run("doctor",args)
                ws.assert_called_with("base","key",expected)
        sessions.cli(["off","--detach"], self.path, None, None)
        self.assertFalse(self.path.exists())

    def test_same_connection_and_changed_connection(self):
        binding = dict(id="mouse", run="a"*32, rev=5)
        self.path.write_text(json.dumps(binding))
        with patch.multiple(mcp,HERE=self.root,ENV_PATH=self.root/".env",RUN_PATH=self.path,
                            CACHE_PATH=self.root/"cache",SESSIONS_PATH=self.root/"sessions"), \
                patch.object(mcp,"verify_connection"),patch.object(mcp,"show_catalog"), \
                patch.object(mcp,"parse_connection") as parse,redirect_stdout(io.StringIO()),redirect_stderr(io.StringIO()):
            parse.return_value=("https://one.invalid","x"*24)
            mcp.ENV_PATH.write_text("BRIDGE_BASE_URL=https://one.invalid\nBRIDGE_TOKEN="+"x"*24)
            mcp.connect(["test"])
            self.assertEqual(json.loads(self.path.read_text()),binding)
            parse.return_value=("https://two.invalid","x"*24)
            mcp.connect(["test"])
            self.assertEqual(json.loads(self.path.read_text()),dict(id="mouse",needs_resume=True))
            with self.assertRaisesRegex(mcp.BridgeError,"resume"):
                mcp.run("blender",["run","file.py"])
            self.path.write_text("{")
            with self.assertRaisesRegex(mcp.BridgeError,"resume"):
                mcp.run("call",["unity.execute_code","{}"])

    def test_conflict_diagnostics_without_echo(self):
        for body, expected in [(b'{"code":"journal_conflict","error":"secret"}',"History record conflict"),
                               (b'{"code":"run_changed"}',"Another run"),(b"secret","diagnostics")]:
            with patch("urllib.request.build_opener") as opener:
                opener.return_value.open.side_effect=urllib.error.HTTPError("url",409,"conflict",{},io.BytesIO(body))
                with self.assertRaisesRegex(mcp.BridgeError,expected) as err:
                    mcp.http_get("https://example.invalid","abc")
                self.assertEqual(err.exception.status,409)
                self.assertNotIn("secret",str(err.exception))
                opener.return_value.open.assert_called_once()

    def test_recent_unbound_activity_is_scoped(self):
        trace_feed.query(dict(clear=True))
        self.addCleanup(trace_feed.query,dict(clear=True))
        def call(editor,linked):
            trace_feed.accept(json.dumps(dict(editor=editor,uid="a",tool="tool",linked=linked)))
        with patch.object(trace_feed.time,"monotonic",return_value=10) as clock:
            call("blender",True)
            call("unity",False)
            self.assertFalse(trace_feed.detached())
            call("blender",False)
            self.assertEqual(trace_feed.detached(),["Blender"])
            call("blender",True)
            self.assertFalse(trace_feed.detached())
            call("blender",False)
            clock.return_value=101
            self.assertFalse(trace_feed.detached())
            clock.return_value=2000
            call("blender",False)
            self.assertFalse(trace_feed.detached())

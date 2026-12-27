import base64
import importlib.util
import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load_engine(tmp: Path):
    data_dir = tmp / "Workspace"
    data_dir.mkdir(parents=True, exist_ok=True)
    agent_dir = tmp / "app" / "binaries" / "agent"
    agent_dir.mkdir(parents=True, exist_ok=True)
    config_dir = tmp / "Config"
    config_dir.mkdir(parents=True, exist_ok=True)

    os.environ["STUDIO_DATA"] = str(data_dir)
    os.environ["STUDIO_AGENT"] = str(agent_dir / "mcp-agent-v12.2.zip")
    os.environ["STUDIO_CONFIG"] = str(config_dir)
    os.environ["STUDIO_ISOLATED"] = "1"

    for p in (str(ROOT), str(ROOT / "desktop")):
        if p not in sys.path:
            sys.path.insert(0, p)

    spec = importlib.util.spec_from_file_location("studio_engine_test522", ROOT / "desktop" / "engine.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Studio522Tests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        import mcp, bridge_proxy
        self.enterContext(patch.object(mcp, "http_get",mcp.http_get))
        for attr in ("HERE","EXCHANGE","LOGS_DIR"):
            self.enterContext(patch.object(bridge_proxy,attr,getattr(bridge_proxy,attr,None),create=True))
        self.enterContext(patch.dict(os.environ))
        self.enterContext(patch.object(tempfile,"tempdir",tempfile.tempdir))

    def test_delete_project_import_bytes_and_sync_import(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            eng = load_engine(tmp)
            eng.legacy = False
            eng.DB.parent.mkdir(parents=True, exist_ok=True)

            with closing(sqlite3.connect(eng.DB)) as db, db:
                db.executescript("""
                    CREATE TABLE revisions(project TEXT, rev INTEGER, ts INTEGER, state TEXT, body TEXT);
                    CREATE TABLE runs(id TEXT PRIMARY KEY, task TEXT, started INTEGER);
                    CREATE TABLE receipts(id INTEGER PRIMARY KEY, run TEXT, tool TEXT, started INTEGER, status TEXT, ended INTEGER);
                    CREATE TABLE diagnostics(receipt INTEGER PRIMARY KEY, http INTEGER, reason TEXT, request_bytes INTEGER);
                    CREATE TABLE messages(seq INTEGER PRIMARY KEY, task TEXT, kind TEXT, body TEXT, created INTEGER, delivered INTEGER, parent INTEGER, nonce TEXT);
                    CREATE TABLE companion(task TEXT PRIMARY KEY, priority TEXT);
                    CREATE TABLE analyses(id INTEGER PRIMARY KEY, task TEXT, rev INTEGER);
                    CREATE TABLE critic_settings(task TEXT PRIMARY KEY, prefs TEXT);
                    CREATE TABLE critiques(id INTEGER PRIMARY KEY, task TEXT, rev INTEGER);
                """)
                db.execute("INSERT INTO revisions VALUES('p_del', 1, 100, 'active', '{}')")
                db.execute("INSERT INTO revisions VALUES('p_keep', 1, 100, 'active', '{}')")
                db.execute("INSERT INTO runs VALUES('r1', 'p_del', 100)")
                db.execute("INSERT INTO runs VALUES('r2', 'p_keep', 100)")
                db.execute("INSERT INTO receipts VALUES(1, 'r1', 'tool_a', 100, 'returned', 101)")
                db.execute("INSERT INTO receipts VALUES(2, 'r2', 'tool_a', 100, 'returned', 101)")
                db.execute("INSERT INTO diagnostics VALUES(1, 200, 'ok', 10)")
                db.execute("INSERT INTO diagnostics VALUES(2, 200, 'ok', 10)")
                db.execute("INSERT INTO messages VALUES(1, 'p_del', 'message', 'hi', 1, NULL, NULL, 'n1')")
                db.execute("INSERT INTO messages VALUES(2, 'p_keep', 'message', 'hi', 1, NULL, NULL, 'n2')")
                db.execute("INSERT INTO companion VALUES('p_del', 'prio')")
                db.execute("INSERT INTO companion VALUES('p_keep', 'prio')")
                db.execute("INSERT INTO analyses VALUES(1, 'p_del', 1)")
                db.execute("INSERT INTO analyses VALUES(2, 'p_keep', 1)")
                db.execute("INSERT INTO critic_settings VALUES('p_del', '{}')")
                db.execute("INSERT INTO critic_settings VALUES('p_keep', '{}')")
                db.execute("INSERT INTO critiques VALUES(1, 'p_del', 1)")
                db.execute("INSERT INTO critiques VALUES(2, 'p_keep', 1)")

            with eng.alerts.lock:
                eng.alerts.runs["p_del"] = {"run": "r1", "last": 0, "busy": 0, "warning": ""}
                eng.alerts.runs["p_keep"] = {"run": "r2", "last": 0, "busy": 0, "warning": ""}

            self.assertTrue(eng.command({"action": "delete_project", "id": "p_del"}))
            self.assertNotIn("p_del", eng.alerts.runs)
            self.assertIn("p_keep", eng.alerts.runs)

            with self.assertRaises(ValueError):
                eng.command({"action": "delete_project", "id": "p_del"})

            with closing(sqlite3.connect(eng.DB)) as db:
                for tbl, col in (
                    ("revisions", "project"),
                    ("runs", "task"),
                    ("messages", "task"),
                    ("companion", "task"),
                    ("analyses", "task"),
                    ("critic_settings", "task"),
                    ("critiques", "task"),
                ):
                    self.assertEqual(db.execute(f"SELECT count(*) FROM {tbl} WHERE {col}='p_del'").fetchone()[0], 0)
                    self.assertEqual(db.execute(f"SELECT count(*) FROM {tbl} WHERE {col}='p_keep'").fetchone()[0], 1)
                self.assertEqual(db.execute("SELECT count(*) FROM receipts WHERE run='r1'").fetchone()[0], 0)
                self.assertEqual(db.execute("SELECT count(*) FROM receipts WHERE run='r2'").fetchone()[0], 1)
                self.assertEqual(db.execute("SELECT count(*) FROM diagnostics WHERE receipt=1").fetchone()[0], 0)
                self.assertEqual(db.execute("SELECT count(*) FROM diagnostics WHERE receipt=2").fetchone()[0], 1)

            # Test import_bytes with PNG data URL
            png_bytes = base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII="
            )
            b64_url = "data:image/png;base64," + base64.b64encode(png_bytes).decode()
            saved = eng.command({"action": "import_bytes", "group": "references", "name": "clipboard.png", "data": b64_url})
            self.assertTrue(saved.startswith("references/clipboard-") and saved.endswith(".png"))
            self.assertEqual((eng.folder("references") / Path(saved).name).read_bytes(), png_bytes)

            with self.assertRaises(ValueError):
                eng.command({"action": "import_bytes", "group": "references", "name": "bad.png", "data": "not-base64!!!"})

            with self.assertRaises(ValueError):
                eng.command({"action": "import_bytes", "group": "references", "name": "empty.png", "data": ""})

            # Oversized payload rejected (> 20 MiB)
            big_b64 = base64.b64encode(b"0" * (20 * 1024 * 1024 + 1)).decode()
            with self.assertRaises(ValueError):
                eng.command({"action": "import_bytes", "group": "references", "name": "huge.png", "data": big_b64})

            # Test sync import
            src = tmp / "sample.txt"
            src.write_text("hello 5.2.2", "utf8")
            imported = eng.command({"action": "import", "group": "references", "paths": [str(src)], "unique": True, "sync": True})
            self.assertEqual(len(imported), 1)
            out_file = eng.folder("references") / Path(imported[0]).name
            self.assertTrue(out_file.is_file())
            self.assertEqual(out_file.read_text("utf8"), "hello 5.2.2")


if __name__ == "__main__":
    unittest.main()

import io
import os
import sqlite3
import tempfile
import unittest
import urllib.error
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from desktop import history_recovery as history, companion


class HistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.home = self.base / "Новая Studio"
        self.root = self.home / "Workspace"
        self.root.mkdir(parents=True)
        self.config = self.base / "config"
        self.old = self.base / "Старая Studio" / "Workspace"

    def seed(self, folder):
        folder.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(folder / history.DB)) as db:
            db.execute("CREATE TABLE revisions(project,rev,ts,state,body)")
            db.executemany("INSERT INTO revisions VALUES('test',?,?, 'active',?)",
                [(1,1000000000,'{"task":"first"}'),(2,2000000000,'{"task":"latest"}')])
            db.commit()

    def find(self,parent=None):
        with patch.dict(os.environ,STUDIO_ISOLATED="1"):
            return history.discover(self.root,self.root,self.home,self.config,parent)

    def test_old_portable_manual_and_back(self):
        self.seed(self.old)
        self.seed(self.root)
        self.assertEqual(self.find(),[])
        matches=self.find(self.base)
        self.assertEqual(len(matches),1)
        self.assertEqual((matches[0]["count"],matches[0]["title"]),(1,"latest"))
        before=[(d/history.DB).read_bytes() for d in (self.old,self.root)]
        history.switch(self.root,self.root,self.config,self.old)
        self.assertEqual((self.home/"workspace.path").read_text("utf8"),str(self.old))
        self.assertEqual(before,[(d/history.DB).read_bytes() for d in (self.old,self.root)])
        self.assertIn(self.root,history.remembered(self.config))
        self.assertEqual(self.find()[0]["path"],str(self.old))

    def test_snapshot_is_a_copy_including_wal(self):
        self.seed(self.root)
        with closing(sqlite3.connect(self.root/history.DB)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("INSERT INTO revisions VALUES('more',1,3,'done','{}')")
            db.commit()
            backup=history.snapshot(self.root)
        self.assertEqual(self.find()[0]["count"],2)
        self.assertEqual(list(backup.iterdir()),[backup/history.DB])
        self.assertEqual(history.snapshot(self.root),backup)
        reopened=Path(history.switch(self.root,self.root,self.config,backup))
        self.assertNotEqual(reopened,backup)
        self.assertEqual(history.check_db(reopened)["count"],2)
        self.assertTrue((backup/history.DB).is_file())

    def test_inaccessible_previous_snapshot(self):
        self.seed(self.root)
        first=history.snapshot(self.root)
        original=(first/history.DB).read_bytes()
        with closing(sqlite3.connect(self.root/history.DB)) as db:
            db.execute("INSERT INTO revisions VALUES('new',1,4,'done','{}')")
            db.commit()
        with patch.object(history.os,"replace",side_effect=PermissionError("denied")):
            second=history.snapshot(self.root)
        self.assertNotEqual(first,second)
        self.assertEqual((first/history.DB).read_bytes(),original)
        self.assertEqual(history.check_db(second,True)["count"],2)
        self.assertEqual(history.snapshot(self.root),second)

    def test_snapshot_replaces_same_workspace_only_after_validation(self):
        self.seed(self.root)
        first = history.snapshot(self.root)
        with closing(sqlite3.connect(self.root/history.DB)) as db:
            db.execute("INSERT INTO revisions VALUES('new',1,4,'done','{}')")
            db.commit()
        with patch.object(history, "clone_history", side_effect=ValueError("failed")):
            with self.assertRaises(ValueError):
                history.snapshot(self.root)
        self.assertEqual(history.check_db(first)["count"], 1)
        self.assertEqual(history.snapshot(self.root), first)
        self.assertEqual(list(first.parent.iterdir()), [first])
        self.assertEqual(history.check_db(first)["count"], 2)
        sibling = self.home / "Other"
        self.seed(sibling)
        self.assertNotEqual(history.snapshot(sibling), first)
        self.assertEqual(history.check_db(first)["count"], 2)

    def test_previous_installer_backup(self):
        backup=self.base/"Studio-5.2"/"Workspace-backup"
        self.seed(backup)
        (backup/"file").write_text("keep")
        restored=Path(history.switch(self.root,self.root,self.config,backup))
        self.assertNotEqual(backup,restored)
        self.assertEqual((restored/"file").read_text(),"keep")

    def test_empty_corrupt_or_same_folder_rejected(self):
        self.assertIsNone(history.snapshot(self.root))
        self.old.mkdir(parents=True)
        for data in (b"",b"broken"):
            (self.old/history.DB).write_bytes(data)
            self.assertEqual(self.find(self.base),[])
            with self.assertRaises((ValueError,sqlite3.Error)):
                history.switch(self.root,self.root,self.config,self.old)
        with self.assertRaises(ValueError):
            history.switch(self.root,self.root,self.config,self.root)
        self.assertFalse((self.home/"workspace.path").exists())

    def test_provider_route_message_does_not_leak_response(self):
        problem=b'{"error":{"message":"Specific routing is not available at this time. private"}}'
        message=companion.provider_error(urllib.error.HTTPError("url",403,"",{},io.BytesIO(problem)))
        self.assertIn("направить",message)
        self.assertNotIn("private",message)
        self.assertNotIn("ключ",message.lower())

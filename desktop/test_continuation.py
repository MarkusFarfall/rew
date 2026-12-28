import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
import work
from desktop.continuation import snapshot


class ContinuationTest(unittest.TestCase):
    def test_snapshot(self):
        with TemporaryDirectory() as d:
            path=Path(d)/"works.db"
            work.Journal(path)
            db=sqlite3.connect(path)
            db.executescript("""
                INSERT INTO runs VALUES ('r','a',1),('s','b',1);
                INSERT INTO receipts VALUES (1,'r','unity.run',1,'failed',2),
                    (2,'r','unity.save',5,'unknown',NULL),(3,'s','other',6,'failed',7);
                INSERT INTO messages VALUES (1,'a','change','fix',5,NULL,NULL,'x');
                CREATE TABLE critic_settings(task,prefs);
                INSERT INTO critic_settings VALUES ('a','{"mode":"auto"}');
                CREATE TABLE critic_remarks(id,task,state,released,text,how,told);
                INSERT INTO critic_remarks VALUES (1,'a','open',1,'light','test',0),
                    (2,'a','open',NULL,'private','x',0),(3,'b','open',2,'other','x',0);
            """)
            for rev in (1,2):
                data={"task":"1. Door\n2. Light","last_update":rev,
                      "plan":[dict(text="Door",state="done",covers=["r1"])]}
                db.execute("INSERT INTO revisions VALUES ('a',?,?,'active',?)",(rev,rev,json.dumps(data)))
            db.commit()
            result=snapshot(path,"a")
            self.assertEqual(result["rev"],2)
            self.assertEqual(result["review"]["no_evidence"],["Door"])
            self.assertEqual(result["review"]["unlinked"][0]["text"],"Light")
            self.assertEqual(result["calls"],[dict(tool="unity.save",status="unknown",n=1)])
            self.assertEqual(result["pending"],[dict(seq=1,body="fix")])
            self.assertEqual([r["text"] for r in result["remarks"]],["light"])
            self.assertEqual(db.execute("SELECT sum(told) FROM critic_remarks").fetchone()[0],0)
            self.assertIsNone(db.execute("SELECT delivered FROM messages").fetchone()[0])
            db.close()

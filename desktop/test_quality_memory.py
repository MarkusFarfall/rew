import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from desktop.quality_memory import report


class QualityTests(unittest.TestCase):
    def test_private_scope(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"projects.sqlite3"
            self.assertEqual(report(p)["tasks"],0)
            self.assertFalse(p.exists())
            db=sqlite3.connect(p)
            db.executescript("""
                CREATE TABLE revisions(project, rev, ts, state, body);
                CREATE TABLE runs(id,task);
                CREATE TABLE receipts(id,run,tool,status);
                CREATE TABLE critic_remarks(task,state,text);
                INSERT INTO revisions VALUES ('a',1,1,'active','{}'),('b',1,2,'active','{}');
                INSERT INTO runs VALUES ('r','a');
                INSERT INTO receipts VALUES (1,'r','unity.run','failed'),(2,'r','unity.run','unknown');
                INSERT INTO critic_remarks VALUES ('b','open','shadow'),('a','disputed','animation'),('a','open','texture secret');
            """)
            db.execute("INSERT INTO revisions VALUES ('a',2,3,'done',?)",(json.dumps({"spec":{"guides":["coop"],"task":"secret","hints":{"skills":["unity-ui"]}}}),))
            db.commit()
            db.close()
            result=report(p,"a")
            self.assertEqual(result["tasks"],1)
            self.assertEqual(result["topics"],{"Материалы":1})
            self.assertEqual(result["guides"],{"coop":1})
            for k in ("failed","repeat","unknown"):
                self.assertEqual(result[k],{"unity.run":1})
            self.assertNotIn("secret",str(result))
            self.assertEqual(report(p)["tasks"],2)

    def test_titles(self):
        from desktop.project_titles import apply, rename
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"projects.sqlite3"
            db=sqlite3.connect(p)
            db.execute("CREATE TABLE revisions(project,rev,body)")
            db.execute("INSERT INTO revisions VALUES ('a',1,?)",(json.dumps({"spec":{"hints":{"title":"Метро"}}}),))
            db.commit()
            db.close()
            rows=[dict(project="a",rev=1)]
            self.assertEqual(apply(p,rows)[0]["title"],"Метро")
            rename(p,"a","Новое имя")
            self.assertEqual(apply(p,rows)[0]["title"],"Новое имя")
            with self.assertRaises(ValueError):
                rename(p,"b","Нет проекта")

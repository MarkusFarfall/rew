import sqlite3,sys,json,unittest,tempfile
from pathlib import Path
from types import SimpleNamespace
import safety,qa_checks,sessions,render_jobs
sys.path.insert(0,str(Path(__file__).parent/"desktop"))
import critic,critic_journal

class Infrastructure691(unittest.TestCase):
    def test_reachable(self):
        def classify(code):
            return safety.mutation("blender",dict(name="execute_blender_code",arguments=dict(code=code)))
        lib="def clear(): bpy.data.objects.remove(o)\ndef build(): clear()\n"
        self.assertIsNone(classify(lib+"print(os.path.join(folder,'file'))"))
        self.assertEqual(classify(lib+"obj.rotation_euler.z=1"),"edit")
        for call in ("build()","clear()","cb=clear; cb()","eval(command)","bpy.ops.object.delete()"):
            self.assertEqual(classify(lib+call),"destructive")
        self.assertEqual(classify("bpy.ops.object.join()"),"edit")

    def test_assets(self):
        for n in ("qa_walnut_tex.png","wood_diff_2k.jpg","normal.png","chair-albedo.jpg","qa_texture01.jpg"):
            self.assertTrue(critic.working_image(n))
        for n in ("v10_main.png","v10_table.png","text.png","product.png"):
            self.assertFalse(critic.working_image(n))
        self.assertIn("центральной",critic.quality_rule(dict(task="комната для презентации")))

    def test_earlier_scope(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory=sqlite3.Row
        db.executescript(sessions.SCHEMA)
        critic_journal.ensure(db)
        db.execute("INSERT INTO messages(nonce,task,kind,created,body) VALUES('test','r','message',20,'убери со стола предметы')")
        for stamp in (10,30):
            db.execute("INSERT INTO critic_remarks(task,text,created,released) VALUES('r','object',?,1)",(stamp,))
        db.execute("insert into critiques(task,rev,stage,round,state,created) values('r',1,'previous',1,'fix',19)")
        db.execute("update critic_remarks set created=21,check_id=1 where created=10")
        rows=critic_journal.listing(db,"r")
        self.assertEqual([x["prior_scope"] for x in rows],[False,True])
        self.assertEqual([x["state"] for x in rows],["open","open"])
        self.assertEqual(["scope" in x for x in critic_journal.for_agent(db,"r")],[True,False])

    def test_owner(self):
        with tempfile.TemporaryDirectory() as tmp:
            j=SimpleNamespace(path=Path(tmp)/"p.sqlite3")
            db=sqlite3.connect(j.path)
            db.executescript(sessions.SCHEMA+"CREATE TABLE IF NOT EXISTS revisions(project,rev,ts,state,body);")
            for task in ("a","b"):
                db.execute("insert into runs values(?,?,1)",(task,task))
                db.execute("insert into revisions values(?,1,1,'active','{}')",(task,))
            db.commit()
            db.close()
            label="job-"+"a"*16
            sessions.track_render(j,"a",label)
            sessions.track_render(j,"a",label,True)
            with self.assertRaises(ValueError):sessions.track_render(j,"b",label,True)

    def test_metrics(self):
        record=dict(scene="abc",checked=4,objects=5,ms=1,total=0,partial=[],findings=[],resources=dict(duplicates=323,external=427))
        report=qa_checks.parse(dict(content=[dict(text="STUDIO_QA "+json.dumps(record))]))
        self.assertEqual(qa_checks.concise(dict(technical=dict(blender=report)))["blender"]["resources"]["duplicates"],323)

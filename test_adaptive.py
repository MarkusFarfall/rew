import json
import time
from unittest.mock import Mock
from test_critic import Base, connection, critic, reply
import task_review
import observations


class Adaptive(Base):
    def report(self):
        return self.journal.dispatch(dict(id="room",op="summary",assess=True))["assessment"]

    def test_profiles(self):
        for task,engine,expected in [
            ("копию моего волнистого попугай с профисинаолньым ригом 1 в1 как на фото","blender",{"identity","motion","anatomy","markings"}),
            ("Исправь кнопку и логику клика","unity",{"ui","regression","behavior","unity"}),
            ("игра дуэль 1в1","unity",{"behavior","unity"}),
            ("Import GLB and fix camera","babylon-blender",{"transfer","regression","babylon"}),
            ("Резервную копию в glTF","auto",{"transfer"}),
            ("verify a CSV","auto",{"outcome"})]:
            result=task_review.criteria(dict(task=task,spec=dict(engine=engine)))
            self.assertEqual({r["id"] for r in result},expected)
        with connection(self.db) as db:
            self.assertEqual(critic.focus_data(db,dict(task="попугая с ригом"))["profile"],"Птицы")
            self.assertEqual(critic.focus_data(db,dict(task="модель с ригом"))["profile"],"Персонажи")

    def test_learning(self):
        check=dict(id="jump",target="landing",state="open",evidence="collision lost at 2 m")
        self.mark(quality_checks=[check])
        self.mark()
        self.assertFalse(self.report()["rethink"])
        self.mark(quality_checks=[dict(check,evidence="lost at 1 m after offset change")])
        self.assertEqual(self.report()["rethink"],["jump"])
        self.assertEqual(self.report()["attempts"][0]["previous"],check["evidence"])
        self.mark(quality_checks=[dict(check,state="verified",evidence="done")])
        self.assertEqual(self.report()["criteria"][-1]["state"],"unproven")
        self.mark(quality_checks=[dict(check,state="verified",evidence="10 landings, 0 misses")])
        self.assertFalse(self.report()["rethink"])
        self.assertEqual(self.report()["criteria"][-1]["state"],"verified")
        self.check().assert_not_called()

    def test_stream(self):
        self.prefs(mode="auto",cadence="balanced",discover=True)
        with connection(self.db) as db:
            start=db.execute("select started from runs where task='room'").fetchone()[0]
            for i in range(2):
                db.execute("insert into receipts(run,tool,started,status) values(?,?,?,?)",(self.run_id,"unity.scene",time.time_ns(),"returned"))
        self.png("renders/room/v1_front.png")
        self.png("renders/room/v1_side.png")
        files=set(observations.inspect(self.root,"room",None,[]))
        critic.discover(self.db,"room",start,files,time.time()+15)
        self.check().assert_not_called()
        from os import utime
        now=time.time()
        for view in ("side","front"):
            path=self.root/"exchange"/self.png("renders/room/v2_"+view+".png")
            utime(path,(now+110,now+110))
        files=set(observations.inspect(self.root,"room",None,[]))
        critic.discover(self.db,"room",start,files,now+125)
        with connection(self.db) as db:
            scope=json.loads(db.execute("select scope from critiques").fetchone()[0])
        self.assertEqual(set(scope),{"renders/room/v2_front.png","renders/room/v2_side.png"})

    def test_overwrite_keeps_first_seen(self):
        self.prefs(mode="auto",cadence="balanced",discover=True)
        with connection(self.db) as db:
            start=db.execute("select started from runs where task='room'").fetchone()[0]
            for i in range(8):
                db.execute("insert into receipts(run,tool,started,status) values(?,?,?,?)",
                           (self.run_id,"blender.scene",time.time_ns(),"returned"))
        preview=self.png("renders/room/front.png")
        files=set(observations.inspect(self.root,"room",None,[]))
        critic.discover(self.db,"room",start,files,time.time()+15)
        with connection(self.db) as db:
            db.execute("update review_windows set first=first-121")
        time.sleep(.02)
        self.png(preview)
        files=set(observations.inspect(self.root,"room",None,[]))
        critic.discover(self.db,"room",start,files,time.time()+15)
        with connection(self.db) as db:
            self.assertEqual(db.execute("select count(*) from critiques where state='pending'").fetchone()[0],1)

    def test_pairs(self):
        self.assertEqual(critic.resolve_pairs({"a":"x"},["d/a"],["p/x","q/x"]),{})
        self.assertEqual(critic.resolve_pairs({"a":"other/x"},["d/a"],["p/x"]),{})
        self.assertEqual(critic.resolve_pairs({"a":"x"},["d/a"],["p/x"]),{"d/a":"p/x"})

    def submit(self,seen):
        ref=self.png("references/my-photo.png")
        frame=self.png("renders/room/v1_front.png")
        with connection(self.db) as db:
            db.execute("update revisions set body=json_set(body,'$.task','копия 1в1 попугая с ригом','$.spec.refs',json(?)) where project='room'",(json.dumps([ref]),))
        self.prefs(mode="auto",agent_refs=False)
        self.mark([frame],checkpoints={"review":{"pairs":{"v1_front.png":"my-photo.png"},
            "regions":{"v1_front.png":[[0,0,.5,.5],[.1,.2,.7,.8]]}}})
        res=reply("pass")
        res["content"][0]["text"]=json.dumps(dict(verdict="pass",summary="ok",views=[dict(frame=1,seen=seen)]))
        send=self.check(Mock(return_value=res))
        self.assertIn("Кадр 1 ↔ R1",self.sent_text(send))
        self.assertEqual(len(self.images(send)),3)
        self.assertEqual(send.call_count,1)
        return self.summary()["state"]

    def test_no_blind_pass(self):
        self.assertEqual(self.submit("A bird"),"unknown")

    def test_pass(self):
        self.assertEqual(self.submit("R1 matched beak position at same angle"),"pass")

    def test_unpaired_exact_needs_comparison(self):
        ref=self.png("references/photo.png")
        frame=self.png("renders/room/v1_front.png")
        with connection(self.db) as db:
            db.execute("update revisions set body=json_set(body,'$.task','как на фото','$.spec.refs',json(?)) where project='room'",(json.dumps([ref]),))
        self.prefs(mode="auto",agent_refs=False)
        self.mark([frame])
        result=reply("pass")
        result["content"][0]["text"]=json.dumps(dict(verdict="pass",summary="ok",views=[dict(frame=1,seen="R3 looks fine")]))
        self.check(Mock(return_value=result))
        self.assertEqual(self.summary()["state"],"unknown")

    def test_similar_once(self):
        import shutil
        self.prefs(mode="auto",discover=True,cadence="balanced")
        first=self.root/"exchange"/self.png("renders/room/v1_side.png")
        for i in (2,3):
            shutil.copyfile(first,first.with_name(f"v{i}_side.png"))
            time.sleep(.01)
        prev=observations.scan(self.db,self.root,{})
        observations.scan(self.db,self.root,prev)
        self.assertIn("v3",self.report()["similar"])
        self.assertIn("общий вид",str(self.inbox()))
        self.assertFalse(self.inbox())
        self.check().assert_not_called()
        self.prefs(mode="off")
        self.assertFalse(self.report()["similar"])

    def test_scope_permissions(self):
        self.prefs(mode="auto",agent_refs=False)
        frame=self.png("renders/room/v2_hero.png")
        ref=self.png("references/room/unapproved.png")
        self.mark([frame],checkpoints={"review":{"pairs":{frame:ref}}})
        send=self.check()
        self.assertNotIn("↔",self.sent_text(send))
        self.assertEqual(len(self.images(send)),1)
        self.assertNotIn("unapproved",self.sent_text(send))

    def test_audit(self):
        tests=task_review.criteria({"task":"Unity UI click","spec":{"engine":"unity","mode":"audit"}})
        self.assertEqual([test["id"] for test in tests],["audit"])

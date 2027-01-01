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

    def test_transition_and_preserved_discrepancy(self):
        row=dict(id="transition",target="coins",state="verified",evidence="1 purchase and reload",
                 comparisons=[dict(label="Coins",expected=80,actual=60,match=True)])
        r=self.mark(quality_checks=[row])
        self.assertEqual(r["checklist_review"]["differences"][0]["actual"],60)
        self.assertEqual(self.report()["criteria"][-1]["state"],"open")
        self.mark(quality_checks=[dict(row,comparisons=[dict(label="Count",expected=1,actual=1)])])
        self.assertEqual(self.report()["criteria"][-1]["state"],"open")
        self.mark(quality_checks=[dict(row,comparisons=[dict(label="Coins",expected=80,actual=80)])])
        self.assertEqual(self.report()["criteria"][-1]["state"],"verified")

    def test_stalled_measurement(self):
        row=dict(id="angle",target="reset",state="verified",evidence="Rotor angle after reset",
                 comparisons=[dict(label="x",expected=0,actual=1)])
        self.mark(quality_checks=[row])
        self.assertFalse(self.report()["stalled"])
        self.mark(quality_checks=[row])
        self.assertEqual(self.report()["stalled"],["angle"])
        with self.assertRaises(ValueError):
            self.mark(quality_checks=[dict(row,comparisons=[dict(label="x",expected=1,actual=1)])])
        self.mark(quality_checks=[dict(row,comparisons=[dict(label="x",expected=0,actual=0)])])
        self.assertFalse(self.report()["rethink"])

    def test_comparison_input(self):
        for value in ([],None,{},[dict(label="v",expected=1,actual=float("nan"))]):
            with self.assertRaises(ValueError):task_review.compare_observations(value)
        result=task_review.compare_observations([dict(label="one",expected=1,actual=True),
                                               dict(label="two",expected=1,actual="1"),
                                               dict(label="three",expected=1.0,actual=1)])
        self.assertEqual([v["match"] for v in result],[False,False,True])

    def test_plan_conflicts(self):
        spec=dict(engine="auto",save=False,task="Модель по фото, цифру закрывает деталь, без рендера",
                  hints=dict(editor="blender",production=dict(checks="Render front, side and top. Gap 0.5 mm")))
        prompt="CONNECTION LINE\n{{BRIDGE_CONNECT}}\nTASK\n"+json.dumps(spec)
        enriched=task_review.apply_plan_review(prompt,spec)
        self.assertTrue(enriched.endswith(prompt))
        self.assertNotIn("blender detail",enriched)
        self.assertEqual({a["id"] for a in task_review.review_plan(spec)},{"views","fit","render","limits"})
        spec.update(task="Зазор 0,5 мм, без рендера",hints=dict(editor="blender",plan=dict(checks="No final renders. 0.5 mm")))
        self.assertEqual(task_review.apply_plan_review(prompt,spec),prompt)

    def test_engine_pair_and_readonly(self):
        spec=dict(task="Сделать лампу с логикой клика после перезапуска",engine="both",save=True)
        keys={c["id"] for c in task_review.criteria(dict(spec=spec))}
        self.assertTrue({"transition","unity","blender"}<=keys)
        spec.update(mode="auto",hints=dict(mode="audit",plan=dict(checks="Запустить Play Mode")))
        self.assertEqual([v["id"] for v in task_review.criteria(dict(spec=spec))],["audit"])
        self.assertEqual(task_review.review_plan(spec)[0]["id"],"readonly")

    def test_detail_comparison(self):
        import inspect_blender, tempfile
        from pathlib import Path
        a=dict(target="Glyph",axis="-y",extent=[1,2,3],projection=[dict(projected=40,visible=32)],unchecked=2)
        b=dict(a,projection=[dict(projected=40,visible=40)])
        self.assertIn("32/40 -> 40/40",inspect_blender.compare_detail(a,b))
        self.assertNotIn("->",inspect_blender.compare_detail(a,dict(b,extent=[3,2,1])))
        self.assertNotIn("->",inspect_blender.compare_detail(a,dict(b,axis="+y")))
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"prior.json"
            p.write_text(json.dumps(a),"utf8")
            self.assertEqual(inspect_blender.load_baseline(p,"Glyph","auto"),a)
            with self.assertRaises(ValueError):inspect_blender.load_baseline(p,"Glyph","+x")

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

    def test_old_attempt_kept_until_resolved(self):
        check=dict(id="landing",target="ground",state="open",evidence="12 cm above floor")
        self.mark(quality_checks=[check])
        self.mark(quality_checks=[dict(check,evidence="6 cm above floor")])
        for i in range(15):self.mark()
        self.assertEqual(self.report()["attempts"][0]["previous"],check["evidence"])
        self.mark(quality_checks=[dict(check,state="verified",evidence="0 cm on 3 runs")])
        self.mark(quality_checks=[check])
        self.assertFalse(self.report()["rethink"])

    def test_local_hint_no_critic_or_writes(self):
        self.prefs(mode="off")
        with connection(self.db) as db:
            for i in range(6):
                db.execute("insert into receipts(run,tool,started,status) values(?,?,?,?)",
                    (self.run_id,"unity.execute_code",time.time_ns(),"returned"))
        def tips():
            return self.journal.dispatch(dict(id="room",op="inbox",run=self.run_id,local_checks=True))
        self.assertFalse(self.inbox())
        tip,=tips()
        self.assertEqual(tip["kind"],"local_check")
        self.assertIn("reset",tip["text"])
        self.assertFalse(tip["reply_required"])
        self.assertFalse(tips())
        with connection(self.db) as db:
            self.assertEqual(db.execute("select count(*) from critiques").fetchone()[0],0)
            self.assertEqual(db.execute("select max(rev) from revisions").fetchone()[0],self.rev)
            for i in range(2):
                db.execute("insert into receipts(run,tool,started,status) values(?,?,?,?)",
                    (self.run_id,"unity.execute_code",time.time_ns(),"failed"))
        self.assertIn("similar",tips()[0]["text"])
        self.assertFalse(tips())

    def test_detail_limits(self):
        import inspect_blender, render_jobs
        script=inspect_blender.detail_code("x","detail-"+"a"*16,"A'\\n","-z")
        compile(script,"test","exec")
        self.assertNotIn("bpy.ops.render",script)
        self.assertNotIn("save_as_mainfile",script)
        with self.assertRaises(ValueError):
            inspect_blender.detail_code("x","../bad","test","-y")
        self.assertEqual(render_jobs.quality_mode(["Side"],proof=True),"workbench")
        self.assertEqual(render_jobs.quality_mode(["Side","--shading"],proof=True),"preview")
        self.assertEqual(render_jobs.quality_mode(["Side","--final"],proof=True),"final")
        with self.assertRaises(ValueError):
            render_jobs.quality_mode(["Side","--final","--shading"],proof=True)

    def test_detail_evidence_and_prompt(self):
        import inspect_blender
        file=self.png("renders/detail-0123456789abcdef.png")
        progress={}
        row=dict(target="Badge",file=file,crossing_candidates=["Support"],unchecked=3,
                 projection=[dict(projected=100,visible=72,blocked_by=[["Latch",28]]),
                             dict(projected=90,visible=90,blocked_by=[])])
        reply={"content":[{"text":"OK\n"+json.dumps(row)}]}
        self.assertFalse(inspect_blender.add_report(progress,reply,"other"))
        self.assertTrue(inspect_blender.add_report(progress,reply,file))
        self.mark([file],review_stage="details geometry",**progress)
        send=self.check()
        text=self.sent_text(send)
        self.assertIn("Support",text)
        self.assertIn("72/100 px visible",text)
        self.assertIn("Latch 28",text)
        self.assertIn("Технический срез",text)
        self.assertNotIn("Оригинал не приложен",text)
        self.assertEqual(len(self.images(send)),1)

    def test_stale_manual_rejected(self):
        self.prefs(mode="manual")
        self.mark([self.png("renders/v1_side.png")],review_stage="version 1")
        old=self.rev
        self.mark([self.png("renders/v2_side.png")],review_stage="version 2")
        with self.assertRaisesRegex(ValueError,"Этап сменился"):
            self.panel(check=True,current=True,stageRev=old)
        self.panel(check=True,current=True,stageRev=self.rev)
        text=self.sent_text(self.check())
        self.assertIn("v2_side",text)
        self.assertNotIn("v1_side",text)

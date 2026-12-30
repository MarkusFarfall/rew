from test_critic import Base, connection, critic
import time
import observations
import services

class Discovery(Base):
    def setUp(self):
        super().setUp()
        self.prefs(mode="auto",discover=True,cadence="balanced")
        with connection(self.db) as db:
            self.start_ns=db.execute("select started from runs where task='room'").fetchone()[0]
            db.executemany("insert into receipts(run,tool,started,status) values(?,?,?,?)",
                [(self.run_id,tool,time.time_ns(),"ok") for tool in ["unity.execute_code","babylon.scene","blender.execute_blender_code"]*3])
        self.png("renders/room/view.png")
        self.png("renders/room/mask.png")
        self.png("renders/other/view.png")
        self.png("renders/room/v1_overlay_left.png")
        self.files=set(observations.inspect(self.root,"room",None,[]))
    def discover(self,delay=110):
        critic.discover(self.db,"room",self.start_ns,self.files,time.time()+delay)
    def counts(self):
        with connection(self.db) as db:
            return [db.execute("select count(*) from "+n).fetchone()[0] for n in ("critic_frames","critiques","revisions")]
    def test_completed_job_owned_by_this_run_only(self):
        import json
        folder=self.root/"exchange"/"renders"
        labels=["job-"+str(i)*16 for i in range(1,7)]
        with connection(self.db) as db:
            for i,label in enumerate(labels):
                rel="renders/"+label+"-01.png"
                self.png(rel)
                db.execute("insert into task_renders values(?,?,?)",(label,"other" if i==1 else "room",self.start_ns+(-1 if i==2 else 10)))
                (folder/(label+".json")).write_text(json.dumps(dict(id=label,files=[rel if i!=3 else "renders/room/mask.png"],
                    total=1,state="running" if i==4 else "done",quality="final" if i==5 else "workbench",snapshot="exports/"+label+".blend")))
        stable={(str(f),f.stat().st_size,f.stat().st_mtime_ns) for f in folder.glob("job-*.png")}
        found=set(observations.inspect(self.root,"room",None,[(labels[0],)]))
        self.assertIn(str(folder/(labels[0]+"-01.png")),{p for p,_,_ in found})
        self.files=stable
        self.discover()
        self.discover()
        self.assertEqual(self.counts(),[1,1,2])
        with connection(self.db) as db:
            self.assertEqual(db.execute("select name from critic_frames").fetchone()[0],"renders/"+labels[0]+"-01.png")

    def test_quiet(self):
        self.discover(30)
        self.assertEqual(self.counts(),[1,0,2])
        self.discover()
        self.discover()
        self.assertEqual(self.counts(),[1,1,2])
        with connection(self.db) as db:
            self.assertEqual(db.execute("select name from critic_frames").fetchone()[0],"renders/room/view.png")
        self.assertEqual(sum(services.activity_windows(self.db,"room")[0]["tools"].values()),9)
        self.assertFalse(services.activity_windows(self.db,"other"))
    def test_mock_review_and_no_repeat(self):
        self.discover()
        self.assertEqual(self.check().call_count,1)
        self.png("renders/room/next.png")
        self.files=set(observations.inspect(self.root,"room",None,[]))
        self.discover()
        self.assertEqual(self.counts(),[2,1,2])

    def test_settings(self):
        self.prefs(mode="auto",discover=False)
        self.discover()
        self.assertEqual(self.counts(),[0,0,2])
        for mode,cadence in [("manual","strict"),("auto","economy")]:
            self.prefs(mode=mode,cadence=cadence,discover=True)
            self.discover()
            self.assertEqual(self.counts(),[1,0,2])
    def test_disabled_and_excluded(self):
        self.discover(10)
        with connection(self.db) as db:
            db.execute("update critic_frames set excluded=1")
        self.discover()
        self.assertEqual(self.counts(),[1,0,2])
    def test_scan(self):
        prev=observations.scan(self.db,self.root,{})
        self.assertEqual(self.counts(),[0,0,2])
        observations.scan(self.db,self.root,prev)
        self.assertEqual(self.counts(),[1,0,2])

    def test_paired_sheets(self):
        self.prefs(mode="auto",discover=True,agent_refs=True,cadence="balanced")
        for n in ["m1_ref1.jpg","m2_ref1.jpg","m2_ref2.jpg","m2_ref2_a.png"]:
            self.png("renders/room/"+n)
            time.sleep(.01)
        self.files=set(observations.inspect(self.root,"room",None,[]))
        self.discover()
        import json
        with connection(self.db) as db:
            self.assertEqual(set(json.loads(db.execute("select scope from critiques").fetchone()[0])),
                {"renders/room/m2_ref1.jpg","renders/room/m2_ref2.jpg"})

    def test_reminder(self):
        import mcp
        local=dict(run=self.run_id,started=1,marked=1)
        self.assertEqual([i for i in range(1,22) if mcp.milestone_due(self.db,local,1,"unity")],[8,20])
        local["marked"]=42
        self.assertFalse(mcp.milestone_due(self.db,local,1,"blender"))
    def reference(self, i):
        name=self.png(f"references/ref{i}.png")
        with connection(self.db) as db:
            db.execute("insert into messages(task,kind,body,created,nonce) values('room','message',?,?,?)",
                       ("Новый вариант [Файлы обменника: "+name+"]",time.time(),str(i)))
        return name

    def test_reference_order(self):
        names=[self.reference(i) for i in range(8)]
        with connection(self.db) as db:
            refs=critic.frames_store.references(db,self.root/"exchange","room",{})
            self.assertEqual([f["name"] for f in refs],names[-6:])

    def new_model(self):
        import json
        label="job-1234567890123456"
        with connection(self.db) as db:
            db.execute("insert into task_renders values(?,?,?)",(label,"room",time.time_ns()))
            db.executemany("insert into receipts(run,tool,started,status) values(?,?,?,?)",
                [(self.run_id,"blender.execute_blender_code",time.time_ns(),"returned") for _ in range(3)])
        folder=self.root/"exchange"/"renders"
        names=[self.png(f"renders/{label}-0{i}.png") for i in (1,2)]
        (folder/(label+".json")).write_text(json.dumps(dict(id=label,files=names,
            total=2,state="done",quality="preview",snapshot="exports/"+label+".blend")))
        self.files.update((str(f),f.stat().st_size,f.stat().st_mtime_ns) for f in folder.glob("job-*.png"))
        return names

    def test_new_reference_new_blender_job(self):
        import json
        self.discover()
        self.check()
        ref=self.reference(1)
        self.discover()
        self.assertEqual(self.counts()[1],1)
        names=self.new_model()
        self.discover()
        with connection(self.db) as db:
            self.assertEqual(set(json.loads(db.execute("select scope from critiques where state='pending'").fetchone()[0])),set(names))
        sent=self.check()
        self.assertIn(ref,str(sent.call_args))
        self.discover()
        self.assertEqual(self.counts()[1:], [2,2])

    def test_changed_original_during_review(self):
        from test_critic import reply
        self.reference(1)
        self.new_model()
        self.discover()
        def change(*args,**kwargs):
            self.reference(2)
            return reply("pass","OK")
        self.check(change)
        with connection(self.db) as db:
            state,note=db.execute("select state,note from critiques").fetchone()
            self.assertEqual(state,"unknown")
            self.assertIn("референс",note)

    def test_photo_before_send_cancels_without_charge(self):
        self.new_model()
        self.discover()
        self.reference(1)
        self.assertEqual(self.check().call_count,0)
        self.discover()
        with connection(self.db) as db:
            self.assertEqual(db.execute("select spent from critic_settings").fetchone()[0],0)
            self.assertEqual([r[0] for r in db.execute("select state from critiques")],["skip"])

    def test_timeout_after_new_variant_no_automatic_retry(self):
        from unittest.mock import Mock
        self.discover()
        self.check()
        self.reference(1)
        self.new_model()
        self.discover()
        send=Mock(side_effect=TimeoutError())
        self.check(send)
        self.reference(2)
        self.discover()
        self.check(send)
        self.assertEqual(send.call_count,1)
        with connection(self.db) as db:
            state,cost=db.execute("select state,cost from critiques order by id desc limit 1").fetchone()
            self.assertEqual(state,"error")
            self.assertGreater(cost,0)

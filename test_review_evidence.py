from test_critic import Base,Mock,reply,remark
import mcp,technical


class EvidenceTests(Base):
    def test_reference_transfer(self):
        path=self.root/"exchange"/self.png("renders/camera.png")
        upload=Mock()
        def progress(enabled):
            self.prefs(mode="auto",agent_refs=enabled)
            data=dict(review_frames=["front"],reference_files={"1":str(path)},reference_sources={"1":"user"})
            def allowed():
                return self.journal.dispatch(dict(op="summary",id="room",run=self.run_id,reference_permission=True))["allowed"]
            mcp.attach_references(data,allowed,upload)
            return data
        self.assertNotIn("reference_files",progress(False))
        upload.assert_not_called()
        self.assertTrue(progress(True)["checkpoints"]["review"]["pairs"]["front"].endswith(".png"))
        upload.assert_called_once_with(path)

    def test_reference_policy(self):
        from reference_policy import BLOCKED, check_source
        page="https://maker.example/catalog"
        for domain in BLOCKED:
            with self.subTest(domain=domain), self.assertRaises(ValueError):
                check_source([page,"https://CDN."+domain.upper()+".:443/image.jpg"])
        for bad in [None, [], [page], [page,"file:///tmp/img"],
                    [page,"https://search.example/?url=https%253A%252F%252Fupload.wikimedia.org%252Fimg"],
                    ["https://images.pexels.com/p",page], [page,"https://pixels.com/",page]]:
            with self.subTest(source=bad), self.assertRaises(ValueError):
                check_source(bad)
        for good in ["user","project",[page,"https://mypixels.com/image.jpg"]]:
            check_source(good)

    def test_batch_source_check_before_transfer(self):
        path=str(self.root/"exchange"/self.png("renders/ref.png"))
        upload=Mock()
        for sources in [{}, {"1":"user","2":["https://example.org","https://images.unsplash.com/a"]}]:
            data=dict(review_frames=["a","b"],reference_files={"1":path,"2":path},reference_sources=sources)
            with self.assertRaises(ValueError):
                mcp.attach_references(data,lambda: True,upload)
            self.assertNotIn("reference_sources", data)
        upload.assert_not_called()

    def test_detail(self):
        first,hero,detail=self.renders(3)
        self.mark([first])
        self.check(Mock(return_value=reply(new=[remark()])))
        idx=self.summary()["remarks"][0]["id"]
        self.mark([hero],critic_progress=[dict(id=idx,state="corrected",frame=detail)])
        self.assertEqual(self.open_remarks()[0]["phase"],"corrected")
        send=self.check(Mock(return_value=reply("pass",old=[dict(id=idx,status="fixed",frame=1)])))
        self.assertIn(detail,self.sent_text(send))
        self.assertIn("frame=2",self.sent_text(send))
        self.assertEqual(len(self.open_remarks()),1)

    def test_verify(self):
        first,detail=self.renders(2)
        self.mark([first])
        self.check(Mock(return_value=reply(new=[remark()])))
        idx=self.summary()["remarks"][0]["id"]
        self.mark(critic_progress=[dict(id=idx,state="verify",frame=detail)])
        self.check(Mock(return_value=reply("pass",old=[dict(id=idx,status="fixed",frame=1)])))
        self.assertFalse(self.open_remarks())

    def test_reuse(self):
        first=self.renders(1)[0]
        self.mark([first])
        self.check()
        self.mark(op="finish",reuse_review=True)
        self.check().assert_not_called()

    def test_measure(self):
        with self.assertRaises(ValueError):
            technical.audit_code(dict(collection="Bike",mm=dict(z=-1)))
        compile(technical.audit_code(dict(collection="Bike",mm=dict(z=960))),"audit","exec")

class DefaultCriticTests(Base):
    def test_new_only(self):
        import critic
        task=dict(op="prepare",id="fresh",spec=dict(history=True,mode="create",task="Bike"))
        self.assertTrue(self.journal.dispatch(task)["created"])
        options=dict(enabled=True,model=critic.GLM,references=True)
        routes={critic.GLM:["v3"]}
        self.assertTrue(critic.initialize_task(self.db,"fresh",options,routes))
        self.assertFalse(self.journal.dispatch(task)["created"])
        self.assertFalse(critic.initialize_task(self.db,"fresh",dict(options,enabled=False),routes))
        self.assertFalse(critic.initialize_task(self.db,"room",options,routes))
        prefs=critic.panel(self.db,dict(id="fresh"))["prefs"]
        self.assertEqual((prefs["model"],prefs["mode"],prefs["cadence"],prefs["budget"],prefs["agent_refs"]),
                         (critic.GLM,"auto","balanced",100000,True))

    def test_global_preferences_preserve_spending_and_leave_legacy_alone(self):
        import critic
        options=dict(enabled=True,mode="auto",model=critic.MODEL,references=True,
                     compare=True,discover=True,auto_send=True,retry_paid=False)
        routes={critic.MODEL:["v2"]}
        before=critic.panel(self.db,dict(id="room"))["prefs"]
        for name in ("fresh1","fresh2"):
            self.journal.dispatch(dict(op="prepare",id=name,spec=dict(history=True,mode="create",task="Rig")))
            self.assertTrue(critic.initialize_task(self.db,name,options,routes))
        with critic.connection(self.db) as db:
            db.execute("UPDATE critic_settings SET spent=12000 WHERE task='fresh1'")
        patch=dict(options,mode="manual",level="Строгий",role="Анимация",budget=40000)
        self.assertEqual(critic.apply_defaults(self.db,patch,routes),2)
        task=critic.panel(self.db,dict(id="fresh1"))
        self.assertEqual(task["spent"],12000)
        self.assertTrue(task["linked"])
        for key in ("level","role","mode","budget","compare","auto_send","retry_paid","discover"):
            self.assertEqual(task["prefs"][key],patch[key])
        self.assertEqual(critic.panel(self.db,dict(id="room"))["prefs"],before)
        self.assertEqual(critic.apply_defaults(self.db,patch,routes,"room"),3)
        self.assertTrue(critic.panel(self.db,dict(id="room"))["linked"])
        with self.assertRaises(ValueError):
            critic.apply_defaults(self.db,options,{})
        with self.assertRaises(ValueError):
            critic.apply_defaults(self.db,dict(options,role="bad"),routes)
        self.assertEqual(critic.panel(self.db,dict(id="fresh2"))["prefs"]["mode"],"manual")
        critic.apply_defaults(self.db,dict(options,enabled=False,mode="off"),{})
        self.assertEqual(critic.panel(self.db,dict(id="room"))["prefs"]["mode"],"off")

    def test_linking_cancels_queued_checks(self):
        import critic
        self.mark(self.renders(1))
        self.assertTrue(critic.panel(self.db,dict(id="room"))["status"]["busy"])
        critic.apply_defaults(self.db,dict(model=critic.MODEL,mode="off",enabled=False),{})
        critic.apply_defaults(self.db,dict(model=critic.MODEL,mode="auto",enabled=True),{critic.MODEL:["v2"]})
        self.assertEqual(critic.panel(self.db,dict(id="room"))["prefs"]["mode"],"off")
        self.assertFalse(critic.panel(self.db,dict(id="room"))["linked"])
        self.assertFalse(critic.panel(self.db,dict(id="room"))["status"]["busy"])

    def test_no_key_or_disabled(self):
        import critic
        for i,(enabled,routes) in enumerate([(True,{}),(False,{critic.MODEL:["v2"]}),(True,{critic.GLM:["v3"]})]):
            name="new"+str(i)
            self.journal.dispatch(dict(op="prepare",id=name,spec=dict(history=True,mode="create",task="Bike")))
            self.assertFalse(critic.initialize_task(self.db,name,dict(enabled=enabled,model=critic.MODEL,references=True),routes))
            prefs=critic.panel(self.db,dict(id=name))["prefs"]
            self.assertEqual(prefs["mode"],"off")
            self.assertFalse(prefs["agent_refs"])

class ViewPairTests(Base):
    def test_leaf_pair(self):
        self.prefs(mode="auto",agent_refs=True)
        frame=self.png("renders/room/front.png")
        ref=self.png("references/room/view.png")
        self.mark([frame],checkpoints={"review":{"pairs":{"front.png":ref}}})
        send=self.check()
        self.assertIn("R1: "+ref,self.sent_text(send))
        self.assertEqual(len(self.images(send)),2)

    def test_ambiguous_leaf_and_wrong_folder(self):
        import critic
        a,b="renders/a/front.png","renders/b/front.png"
        self.assertEqual(critic.match_result_pairs({"front.png":"ref"},[a,b]),{})
        self.assertEqual(critic.match_result_pairs({a:"ref"},[b]),{})
        self.assertEqual(critic.match_result_pairs({"front.png":"x",a:"ref"},[a]),{a:"ref"})

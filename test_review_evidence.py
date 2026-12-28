from test_critic import Base,Mock,reply,remark
import mcp,technical


class EvidenceTests(Base):
    def test_reference_transfer(self):
        path=self.root/"exchange"/self.png("renders/camera.png")
        upload=Mock()
        def progress(enabled):
            self.prefs(mode="auto",agent_refs=enabled)
            data=dict(review_frames=["front"],reference_files={"1":str(path)})
            def allowed():
                return self.journal.dispatch(dict(op="summary",id="room",run=self.run_id,reference_permission=True))["allowed"]
            mcp.attach_references(data,allowed,upload)
            return data
        self.assertNotIn("reference_files",progress(False))
        upload.assert_not_called()
        self.assertTrue(progress(True)["checkpoints"]["review"]["pairs"]["front"].endswith(".png"))
        upload.assert_called_once_with(path)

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

    def test_no_key_or_disabled(self):
        import critic
        for i,(enabled,routes) in enumerate([(True,{}),(False,{critic.MODEL:["v2"]}),(True,{critic.GLM:["v3"]})]):
            name="new"+str(i)
            self.journal.dispatch(dict(op="prepare",id=name,spec=dict(history=True,mode="create",task="Bike")))
            self.assertFalse(critic.initialize_task(self.db,name,dict(enabled=enabled,model=critic.MODEL,references=True),routes))
            prefs=critic.panel(self.db,dict(id=name))["prefs"]
            self.assertEqual(prefs["mode"],"off")
            self.assertFalse(prefs["agent_refs"])

from test_critic import Base, critic, connection, reply, remark, Mock


class ProjectPause(Base):
    def defaults(self, mode):
        critic.apply_defaults(self.db, dict(enabled=True, mode=mode, model=critic.MODEL),
                              {critic.MODEL: True}, include="room")

    def test_pause_is_local_and_persists(self):
        self.start("other", "b"*32)
        critic.panel(self.db,dict(id="other",prefs=dict(critic.DEFAULT,mode="auto")))
        self.defaults("auto")
        self.assertEqual(self.panel(projectOff=True)["prefs"]["mode"],"off")
        self.assertEqual(critic.panel(self.db,dict(id="other"))["prefs"]["mode"],"auto")
        self.defaults("manual")
        state=self.panel()
        self.assertTrue(state["linked"])
        self.assertTrue(state["projectOff"])
        self.assertEqual(state["prefs"]["mode"],"off")
        self.assertEqual(self.panel(projectOff=False)["prefs"]["mode"],"manual")

    def test_global_off_wins(self):
        self.defaults("auto")
        self.panel(projectOff=True)
        self.defaults("off")
        self.assertEqual(self.panel(projectOff=False)["prefs"]["mode"],"off")

    def test_cancel_queue_finish_without_review(self):
        self.assertEqual(self.mark(self.renders(1),review_stage="front")["critic"]["state"],"pending")
        self.panel(projectOff=True)
        self.assertEqual(self.check().call_count,0)
        self.assertEqual(self.summary()["state"],"skip")
        self.assertIn("self_check",self.journal.dispatch(dict(id="room",op="handoff"))["handoff"]["memory"])
        result=self.mark(op="finish")
        self.assertNotIn("critic",result)
        self.assertIn("self_check",result)
        self.assertNotIn("coverage",result)
        self.assertIn("close_request",result["data"])

    def test_switch_during_request_keeps_cost_without_remarks(self):
        self.mark(self.renders(1),review_stage="front")
        def pause(*args,**kwargs):
            self.panel(projectOff=True)
            return reply("fix","Problem",new=[remark()])
        self.check(Mock(side_effect=pause))
        state=self.panel()
        self.assertGreater(state["spent"],0)
        self.assertFalse(state["remarks"])
        self.assertEqual(self.inbox(),[])
        self.assertEqual(self.panel(projectOff=False)["spent"],state["spent"])
        self.assertEqual(self.check().call_count,0)

    def test_prior_issues_are_history(self):
        self.mark(self.renders(1),review_stage="front")
        self.check(Mock(return_value=reply("fix","Problem",new=[remark()])))
        self.inbox()
        self.panel(projectOff=True)
        self.assertNotIn("unresolved_remarks",self.mark())
        self.assertTrue(self.panel()["remarks"])

    def test_local_comparison_handoff(self):
        import technical
        self.panel(projectOff=True)
        ref=self.root/"exchange"/self.png("references/watch.png")
        result=self.root/"exchange"/self.png("renders/watch.png")
        pair=[[.1,.1,.9,.9],[.2,.2,.8,.8]]
        sheet=technical.compare_views(ref,result,self.root/"side.png",dict(regions={"buttons":pair}))
        self.assertEqual(sheet["regions"][0]["label"],"buttons")
        issue=dict(id="case.side",target="Button gap",state="open",evidence="Extra center part")
        self.mark(quality_checks=[issue])
        memory=self.journal.dispatch(dict(id="room",op="handoff"))["handoff"]["memory"]
        self.assertNotIn("review compare",memory["self_check"])
        self.assertIn(issue,memory["continuity"]["quality"])
        self.assertEqual(self.check().call_count,0)
        self.assertEqual(self.panel()["spent"],0)

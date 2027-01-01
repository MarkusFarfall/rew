import qa_checks
import studio_export
from test_critic import Base


class Outcomes(Base):
    def test_finish_and_resume(self):
        self.prefs(mode="off")
        rows=[dict(id="design",title="Layout",check="Inspect the layout after reload")]
        run="b"*32
        self.start("page",run,webProject=dict(edit=True),outcomes=rows,outcomeEvidence=True)
        def finish(evidence):
            claim=dict(id="outcome.design",state="verified",target="Layout",evidence=evidence)
            answer=self.journal.dispatch(dict(op="finish",id="page",run=run,rev=self.rev,
                data=dict(verified="checked",next="review",quality_checks=[claim])))
            self.rev=answer["rev"]
            return answer["data"]
        self.assertEqual(finish(rows[0]["check"])["review_required"],["outcome.design"])
        result=finish("job mobile390, header and tabs visible after reload")
        self.assertEqual(result["outcome_report"][0]["state"],"verified")
        self.assertNotIn("review_required",result)

    def test_block_and_legacy(self):
        spec=dict(webProject=dict(edit=True),outcomes=[dict(id="model",blocked="No Blender")])
        data=dict(spec=spec,quality_checks=[dict(id="outcome.model",state="verified",evidence="Blender export successful")])
        self.assertFalse(qa_checks.outstanding(data))
        spec["outcomeEvidence"]=True
        self.assertEqual(qa_checks.outstanding(data),["outcome.model"])
        self.assertEqual(qa_checks.outcome_report(data)[0]["state"],"blocked")
        spec.pop("webProject")
        self.assertFalse(qa_checks.outstanding(data))

    def test_monochrome_and_texture(self):
        expected={"A":{"Gray":([.5]*3,None)},"B":{"Cloth":(None,"fabric")}}
        actual={"A":{0:dict(name="Gray",rgb=[.5]*3,image=None)},"B":{1:dict(name="Cloth",rgb=[.5]*3,image="fabric")}}
        self.assertFalse(studio_export.differences(expected,actual))
        actual["B"][1]["image"]=None
        self.assertEqual(studio_export.differences(expected,actual),[("texture","Cloth")])
        actual["A"][0]["name"]="Cloth"
        self.assertIn(("assignment","A"),studio_export.differences(expected,actual))

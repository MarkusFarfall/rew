from test_critic import Base, critic
import technical
import task_review
from PIL import Image


class QualityTests(Base):
    def test_stages(self):
        self.assertFalse(critic.exact_visual("Unity игра дуэль 1в1"))
        self.assertTrue(critic.exact_visual("Twizy 1в1"))
        self.assertTrue(critic.exact_visual("1:1"))
        self.assertIn("Play Mode",critic.quality_rule({"task":"меню","spec":{"engine":"unity"}}))
        self.assertIn("resize",critic.quality_rule({"task":"импорт","spec":{"engine":"babylon-blender"}}))
        logic={"task":"исправь логику скрипта","spec":{"engine":"unity"}}
        self.assertIn("видимые состояния",critic.quality_rule(logic))
        self.assertIn("проверяет агент отдельно",critic.quality_rule(logic))
        self.assertTrue({"behavior","regression","unity"} <= {t["id"] for t in task_review.criteria(logic)})
        self.assertIn("переполнение",critic.stage_focus("UI layout"))

    def test_memory(self):
        issue=dict(id="restart",target="Play mode",state="open",evidence="HP not reset")
        self.mark(quality_checks=[issue])
        self.mark()
        self.assertEqual(self.panel()["quality"],[issue])
        res=self.journal.dispatch(dict(op="handoff",id="room"))["handoff"]
        self.assertEqual(res["memory"]["continuity"]["quality"],[issue])
        self.mark(quality_checks=[dict(issue,state="verified",evidence="HP=100")])
        self.assertEqual(self.panel()["quality"],[])

    def test_masks(self):
        self.prefs(mode="auto",agent_refs=True)
        source=self.png("references/room/ref.png")
        result=self.png("renders/front.png")
        for i,k in enumerate((source,result)):
            image=Image.new("L",(64,48))
            image.paste(255,(10+i,10,20+i,20))
            image.save(self.root/"exchange"/k)
        out=self.root/"diff.png"
        score=technical.silhouette(*[(self.root/"exchange"/k).read_bytes() for k in (source,result)],out)
        self.assertEqual(score["extra_px"],10)
        self.assertEqual(score["missing_px"],10)
        with Image.open(out) as im:self.assertEqual(im.getpixel((10,12)),(255,0,0))
        self.mark([result],checkpoints={"review":{"aligned":["front.png"],"pairs":{"front.png":source},
             "features":[dict(requirement="door gap",view="front",private="NO_SEND")],
             "tests":[dict(test="Click",actual="opens panel")]}})
        text=self.sent_text(self.check())
        for s in ("0.8182","door gap","opens panel"):self.assertIn(s,text)
        self.assertNotIn("NO_SEND",text)

    def test_no_false_comparison(self):
        path=self.root/"exchange"/self.png("renders/front.png")
        with self.assertRaises(ValueError):technical.silhouette(path.read_bytes(),path.read_bytes())

    def test_logic_needs_no_image(self):
        self.mark(quality_checks=[dict(id="input",state="verified",target="button",evidence="test passed")])
        self.check().assert_not_called()

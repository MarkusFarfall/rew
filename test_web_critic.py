"""The browser and the visual review provide independent evidence."""
from unittest.mock import patch
import json, os, time, unittest
import web_project as web
from test_critic import Base, reply, critic


class BrowserEvidence(Base):
    def start(self,name,run,**extra):
        super().start(name,run,webProject={"stack":["HTML"]},save=True)
        self.project=web.desktop(self.root,dict(op="new"))["root"]
        web.grant(self.root,name,dict(root=self.project),dict(history=True,mode="edit"))

    def capture(self,jid="phone",bad=False,status=200):
        def render(root,cfg,params,out):
            out.write_bytes((self.root/"exchange"/self.png("fixture.png")).read_bytes())
            return dict(sha256=web.sha(out),viewport=[390,800],cropped=False,ok=not bad,layout=dict(hmr=False),
                        documentStatus=status,issues=[dict(kind="step",step=2,detail="PRIVATE_DOM")] if bad else [],
                        regions=[dict(step=1,xywh=[4,60,300,123])],
                        steps=[dict(op="inspect",ok=True,selector="PRIVATE_SELECTOR"),dict(op="state",ok=not bad)])
        with patch.object(web,"capture",render):
            web.dispatch(self.db,dict(run=self.run_id,action="check",job=jid,params={}))
            for _ in range(100):
                job=web.dispatch(self.db,dict(run=self.run_id,action="status",job=jid,params={}))
                if job["state"]!="running":break
                time.sleep(.02)
        self.assertEqual(job["state"],"done",job)
        return web.check_folder(self.root,"room",jid)/"page.png"

    @unittest.skipUnless(os.environ.get("STUDIO_TEST_EDGE"),"requires Edge")
    def test_long_windows_profile(self):
        from pathlib import Path
        base=self.root/("длинная папка "*4).strip()/"WebStudio"
        output=web.check_folder(base.parent,"demo","one")/"page.png"
        output.parent.mkdir(parents=True)
        res=web.capture(Path(self.project),{},{"width":390},output)
        self.assertTrue(res["ok"],res["issues"])
        self.assertFalse(list(base.glob("edge-*")))

    def test_behavior_veto(self):
        self.capture(bad=True)
        output=self.mark(web_checks=["phone"])
        self.assertEqual(output["critic"]["state"],"pending")
        proof=output["data"]["web_evidence"]
        self.assertNotIn("PRIVATE",json.dumps(proof))
        self.assertIn("xywh",json.dumps(proof))
        seen=self.check()
        self.assertEqual(seen.call_count,1)
        self.assertIn("xywh",str(seen.call_args))
        self.assertNotIn("PRIVATE_",str(seen.call_args))
        self.assertEqual(self.summary()["state"],"unknown")
        self.assertFalse(critic.panel(self.db,dict(id="room"))["browser"][0]["ok"])

    def test_repeat_pending(self):
        self.capture()
        first=self.mark(web_checks=["phone"])
        second=self.mark(web_checks=["phone"])
        with critic.connection(self.db) as conn:
            self.assertEqual(1,conn.execute("select count(*) from critiques").fetchone()[0])
        self.assertEqual(self.summary(first["rev"])["state"],"pending")
        self.assertEqual(self.summary(second["rev"])["state"],"pending")
        self.assertEqual(self.check().call_count,1)
        self.assertEqual(self.summary(first["rev"])["state"],"pass")
        self.assertEqual(self.summary(second["rev"])["state"],"pass")

    def test_phone_sharpness(self):
        import io,base64,critic_frames
        from PIL import Image
        rows=[{"name":self.png("renders/web-phone.png",(390,790))},{"name":self.png("renders/web-wide.png",(1100,790))}]
        encoded,used,refs,missing=critic_frames.sheets(self.root/"exchange",rows,[])
        self.assertFalse(missing)
        with Image.open(io.BytesIO(base64.b64decode(encoded[0]))) as im:
            self.assertGreaterEqual(im.width,1490)
            self.assertGreaterEqual(im.height,790)

    def test_normal_and_off(self):
        self.capture()
        self.mark(web_checks=["phone"])
        self.check()
        self.assertEqual(self.summary()["state"],"pass")
        self.prefs(mode="off")
        self.capture("next")
        self.mark(web_checks=["next"])
        self.assertEqual(self.check().call_count,0)

    def test_reject_wrong_or_bad_job(self):
        with self.assertRaises(ValueError):self.mark(web_checks=["foreign"])
        self.capture("invalid",status=404)
        with self.assertRaises(ValueError):self.mark(web_checks=["invalid"])
        png=self.capture()
        with self.assertRaises(ValueError):self.mark(web_checks=["phone","phone"])
        png.write_bytes(b"edited")
        with self.assertRaises(ValueError):self.mark(web_checks=["phone"])
        self.assertEqual(self.check().call_count,0)

    def test_changed_sources_and_revoked_grant(self):
        from pathlib import Path
        self.capture()
        (Path(self.project)/"page.js").write_text("change")
        with self.assertRaises(ValueError):self.mark(web_checks=["phone"])
        self.capture("second")
        self.mark(web_checks=["second"])
        web.desktop(self.root,dict(op="revoke",id="room"))
        self.assertEqual(self.check().call_count,0)
        self.assertNotEqual(self.summary()["state"],"pass")

    def test_change_in_flight(self):
        def send(*args):
            web.desktop(self.root,dict(op="revoke",id="room"))
            return reply("pass","stale")
        self.capture()
        self.mark(web_checks=["phone"])
        self.check(send)
        out=self.summary()
        self.assertEqual(out["state"],"unknown")
        self.assertNotIn("stale",json.dumps(out))


if __name__=="__main__":
    unittest.main()

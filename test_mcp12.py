import io
import json
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import bridge_proxy as proxy
import exchange
import mcp
import render_jobs
import sessions


class Bridge12(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        exchange.prepare(self.root)
        self.runfile = self.root/".bound"

    def test_final_wait_and_timeout(self):
        for op, ready, expected in [("finish",40,"fix"),("finish",300,"timeout"),("mark",40,"pending")]:
            self.runfile.write_text(json.dumps(dict(id="demo",run="a"*32,rev=1)))
            clock=[0]
            def send(q):
                if q["op"]=="summary":
                    return dict(state="running" if clock[0]<ready else "fix")
                return dict(data=dict(state="active",close_request="finish"),rev=2,critic=dict(state="pending",wait=15))
            out=io.StringIO()
            with patch.object(sessions.time,"monotonic",lambda:clock[0]),patch.object(sessions.time,"sleep",lambda secs:clock.__setitem__(0,clock[0]+secs)),redirect_stdout(out):
                sessions.cli([op,"{}"], self.runfile, send, json.loads)
            self.assertEqual(json.loads(out.getvalue())["critic"]["state"],expected)
            self.assertLessEqual(clock[0],165 if op=="finish" else 0)

    def test_nested(self):
        from PIL import Image
        group=self.root/"renders"/"Вид 1"
        group.mkdir()
        names=["renders/Вид 1/a.png","renders/Вид 1/b.png"]
        for n,col in zip(names,("white","black")):
            Image.new("RGB",(80,64),col).save(self.root/n)
        for bad in ["renders/../test.png","renders//x.png","renders/a:/x.png","other/a.png","/a.png","renders/CON/x.png"]:
            with self.assertRaises(ValueError):
                exchange.exchange_path(self.root,bad)
        class Handler(proxy.BridgeHandler):
            cfg={"token":"test-only"}
        with patch.object(proxy,"EXCHANGE",self.root), proxy.BridgeServer(("127.0.0.1",0),Handler) as srv:
            import work
            srv.journal=work.Journal(self.root/"projects.sqlite3")
            threading.Thread(target=srv.serve_forever,daemon=True).start()
            def run(cmd,*args):
                out=io.StringIO()
                with patch.object(mcp,"RUN_PATH",self.runfile),patch.object(mcp,"load_env",return_value=("http://127.0.0.1:"+str(srv.server_port),"test-only")),redirect_stdout(out):
                    mcp.run(cmd,list(args))
                return out.getvalue()
            try:
                dest=self.root/"download"
                run("file","sync",str(dest),*names)
                self.assertIn("cached",run("file","get-many",str(dest),*names))
                self.assertEqual((dest/names[0]).read_bytes(),(self.root/names[0]).read_bytes())
                self.assertEqual(json.loads(run("image","inspect",names[0]))["size"],[80,64])
                run("image","crop",str(dest/"crop.jpg"),names[0],"2","4","22","14")
                with Image.open(dest/"crop.jpg") as im:self.assertEqual(im.size,(22,14))
                diff=json.loads(run("image","diff",str(dest/"diff.jpg"),*names))
                self.assertEqual(diff["frames"][0]["changed_box"],[0,0,80,64])
                self.assertEqual(len(run("image","sheet",str(dest/"sheet.jpg"),*(names*9)).splitlines()),2)
                job="job-0011223344556677"
                (self.root/"renders"/(job+".json")).write_text(json.dumps(dict(id=job,state="done",files=names,total=2)))
                self.assertEqual(json.loads(run("blender","jobs"))["progress"][0]["done"],2)
                self.assertIn("done",run("blender","jobs",job))
                self.runfile.write_text(json.dumps(dict(id="room",rev=1,run="a"*32)))
                with patch.object(sessions,"cli") as cli:
                    run("review","submit",'{"verified":"ok","next":"audit"}',*names,names[0])
                    self.assertEqual(json.loads(cli.call_args.args[0][1])["review_frames"],names)
                    with self.assertRaises(ValueError):
                        run("review","submit","{}","--job",job)
                    outputs=[f"renders/{job}-{n:02d}.png" for n in (1,2)]
                    for src,target in zip(names,outputs):
                        (self.root/target).write_bytes((self.root/src).read_bytes())
                    (self.root/"renders"/(job+".json")).write_text(json.dumps(dict(id=job,state="done",files=outputs,total=2)))
                    run("review","submit","{}","--job",job)
                    self.assertEqual(json.loads(cli.call_args.args[0][1])["review_frames"],outputs)
                    cli.reset_mock()
                    progress=json.dumps(dict(verified="ready",next="inspect"))
                    prepared=json.loads(run("review","prepare",str(dest/"review"),*outputs,"--submit",progress))
                    self.assertEqual(prepared["review_frames"],outputs)
                    self.assertTrue(Path(prepared["sheets"][0]["path"]).exists())
                    self.assertEqual(json.loads(cli.call_args.args[0][1])["review_total"],2)
                    cli.reset_mock()
                    args=["proof",str(dest/"qa"),"--job",job,"--wait","0","--submit",progress]
                    report=json.loads(run("blender",*args))
                    self.assertTrue(Path(report["sheets"][0]["path"]).is_file())
                    self.assertEqual(json.loads(cli.call_args.args[0][1])["review_frames"],outputs)
                    cli.reset_mock()
                    for state in ("running","error"):
                        (self.root/"renders"/(job+".json")).write_text(json.dumps(dict(id=job,state=state,files=outputs[:1],total=2)))
                        self.assertEqual(json.loads(run("blender",*args))["done"],1)
                        cli.assert_not_called()
                    (self.root/"renders"/(job+".json")).write_text(json.dumps(dict(id=job,state="done",files=names,total=2)))
                    with self.assertRaises(ValueError):
                        run("blender",*args)
                    cli.assert_not_called()
            finally:
                srv.shutdown()

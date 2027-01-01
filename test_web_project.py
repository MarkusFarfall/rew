import json, tempfile, unittest, time, urllib.request, io, contextlib, shutil, os
from pathlib import Path
from unittest.mock import patch
import web_project as w, web_cli, work


class Web(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name).resolve()/"Студия тест"
        self.home.mkdir()
        self.db=work.Journal(self.home/"projects.sqlite3")
        self.root=Path(w.desktop(self.home,dict(op="new"))["root"])
        self.spec=dict(task="check project",history=True,save=True,mode="create")
        self.cfg=dict(root=str(self.root),edit=True,input=True)
        self.runid="a"*32
        self.db.dispatch(dict(op="begin",id="task",spec=self.spec,run=self.runid))
        w.grant(self.home,"task",self.cfg,self.spec)

    def send(self,action,job=None,**params):
        return w.dispatch(self.db.path,dict(run=self.runid,action=action,job=job,params=params))

    def wait(self,job):
        until=time.time()+78
        while time.time()<until:
            r=self.send("status",job)
            if r["state"]!="running":return r
            time.sleep(.06)
        self.fail("job timed out")

    def test_interruption(self):
        file=self.root/"main.js"
        original=file.read_bytes()
        options=dict(files=[dict(path=file.name,before=w.sha(file),text="test")],
                     check=dict(steps=[dict(op="visible",selector="#ok")]))
        with patch.object(w,"capture",side_effect=TimeoutError()):
            self.send("trial","fault",**options)
            report=self.wait("fault")["result"]
        self.assertTrue(report["restored"])
        self.assertEqual(file.read_bytes(),original)
        with patch.object(w,"capture",return_value=dict(ok=True,documentStatus=200)):
            self.send("trial","crash",**options)
            self.assertTrue(self.wait("crash")["result"]["ok"])
        with w.registry(self.home) as db:
            db.execute("UPDATE webjobs SET state='running',answer='null' WHERE id='crash'")
            with patch.object(w,"worker_alive",return_value=False):
                w.recover_jobs(db,self.home,self.root)
        self.assertEqual(file.read_bytes(),original)
        self.assertTrue(self.send("status","crash")["result"]["restored"])

    def test_batch(self):
        p=self.root/"main.js"
        old=p.read_bytes()
        files=[dict(path="main.js",before=w.sha(p),text="changed"),dict(path="ui/style.css",before=None,text="css")]
        self.send("apply","test",files=files)
        self.assertEqual(self.wait("test")["state"],"done")
        self.assertEqual(self.send("apply","test",files=files)["state"],"done")
        with self.assertRaises(ValueError):self.send("apply","test",files=[])
        self.send("apply","again",files=files)
        self.assertEqual(self.wait("again")["state"],"error")
        (self.root/"ui/style.css").write_text("manual")
        w.dispatch(self.db.path,dict(run=self.runid,action="restore",job="undo",params={"job":"test"}))
        self.assertEqual(self.wait("undo")["result"]["conflicts"],["ui/style.css"])
        self.assertEqual(p.read_bytes(),old)
        self.assertEqual((self.root/"ui/style.css").read_text(),"manual")

    def test_desktop_undo(self):
        a,b=self.root/"main.js",self.root/"new.css"
        before=a.read_bytes()
        self.send("apply","edit",files=[dict(path=a.name,before=w.sha(a),text="one"),dict(path=b.name,before=None,text="two")])
        self.assertEqual(self.wait("edit")["state"],"done")
        def desk(op):return w.desktop(self.home,dict(op=op,id="task",job="edit"))
        self.assertEqual(desk("timeline")[0]["files"],["main.js","new.css"])
        a.write_text("user")
        with self.assertRaises(ValueError):desk("undo")
        self.assertEqual(b.read_text(),"two")
        a.write_text("one")
        self.assertTrue(desk("undo")["restored"])
        self.assertFalse(b.exists())
        self.assertEqual(a.read_bytes(),before)
        self.assertEqual(desk("timeline")[0]["original"],"edit")
        desk("revoke")
        with self.assertRaises(ValueError):desk("timeline")

    def test_interrupted(self):
        p=self.root/"main.js"
        old=p.read_bytes()
        folder=self.home/"backup"
        folder.mkdir()
        original=w.replace
        def fault(p,*a):
            if p.name=="2.js":raise OSError("disk full")
            original(p,*a)
        with patch.object(w,"replace",fault),self.assertRaises(OSError):
            w.mutate(self.root,folder,dict(files=[dict(path="main.js",before=w.sha(p),text="test"),dict(path="2.js",before=None,text="fail")]),self.home,lambda:None)
        self.assertEqual(p.read_bytes(),old)

    def test_isolation(self):
        self.assertIn("index.html",[x["path"] for x in self.send("overview")["files"]])
        for path in ("../a.txt","c:/a.txt",".env",".git/config","aux.js","a.js:bad","node_modules/x.js","private/a.json"):
            with self.assertRaises(ValueError):self.send("hash",path=path)
        self.db.dispatch(dict(op="resume",id="task",run="b"*32))
        with self.assertRaises(ValueError):self.send("overview")
        self.runid="b"*32
        self.assertTrue(self.send("overview")["edit"])
        w.desktop(self.home,dict(op="revoke",id="task"))
        with self.assertRaises(ValueError):self.send("overview")
        w.grant(self.home,"task",dict(root=str(self.root)),self.spec)
        with self.assertRaises(ValueError):self.send("apply","edit",files=[])
        self.assertFalse(self.send("overview")["edit"])

    @unittest.skipUnless(os.environ.get("STUDIO_TEST_GLB"),"requires test GLB")
    def test_export(self):
        (self.home/"exchange").mkdir()
        p=self.home/"exchange"/"model.glb"
        shutil.copyfile(os.environ["STUDIO_TEST_GLB"],p)
        self.send("apply","asset",files=[dict(path="public/part.glb",asset="model.glb",sha256=w.sha(p),before=None)])
        self.assertEqual(self.wait("asset")["state"],"done")
        r=self.send("glb",path="public/part.glb")
        self.assertEqual(r["sha256"],w.sha(p))
        self.assertEqual(r["nodes"],["Body","Door"])
        self.assertEqual(r["meshes"],2)

    @unittest.skipUnless(os.environ.get("STUDIO_TEST_GLB") and os.environ.get("STUDIO_TEST_EDGE"),"requires GLB and Edge")
    def test_starter(self):
        root=Path(w.desktop(self.home,dict(op="three"))["root"])
        shutil.copyfile(os.environ["STUDIO_TEST_GLB"],root/"demo.glb")
        (root/"model.json").write_text('{"asset":"demo.glb"}')
        q={"steps":[{"op":"state","attr":"data-ready","value":"true","selector":"canvas"},{"op":"scene","selector":"canvas"}]}
        r=w.capture(root,{},q,self.home/"result.png")
        self.assertTrue(r["ok"],r["issues"])
        self.assertIn("Door",[o["name"] for o in r["steps"][1]["scene"]["objects"]])

    def test_server(self):
        q=dict(root=str(self.root),op="start")
        url=w.desktop(self.home,q)
        try:
            self.assertEqual(w.desktop(self.home,q),url)
            # Always exercise the local server, even on machines with a system proxy.
            direct=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with direct.open(url) as res:self.assertIn(b"main.js",res.read())
            with self.assertRaises(urllib.error.HTTPError):direct.open(url+"/.env")
        finally:w.desktop(self.home,{**q,"op":"stop"})

    @unittest.skipUnless(os.environ.get("STUDIO_TEST_EDGE"),"requires Edge")
    def test_real_browser(self):
        shot=self.home/"check.png"
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            web_cli.cli(["check","first","{}",str(shot)],self.runid,lambda q:w.dispatch(self.db.path,q),json.loads)
        self.assertEqual(w.sha(shot),json.loads(out.getvalue())["result"]["sha256"])
        self.assertTrue(w.desktop(self.home,dict(op="snapshot",id="task",job="first"))["image"])
        (self.root/"index.html").write_text("new")
        stale=w.dispatch(self.db.path,dict(action="check",run=self.runid,job="first",params={},wait=True))
        self.assertTrue(stale["result"]["stale"])

    @unittest.skipUnless(os.environ.get("STUDIO_TEST_ASSEMBLY") and os.environ.get("STUDIO_TEST_EDGE"),"requires assembly")
    def test_model_pipeline(self):
        fixture=Path(os.environ["STUDIO_TEST_ASSEMBLY"])
        w.desktop(self.home,dict(op="revoke",id="task"))
        w.grant(self.home,"task",self.cfg,dict(self.spec,webProject=dict(blender=True)))
        w.starter(self.root)
        src=self.home/"Projects/task/source.blend"
        asset=self.home/"exchange/delivery.glb"
        for f in (src,asset):f.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(fixture/"assembly.blend",src)
        shutil.copyfile(fixture/"draco.glb",asset)
        (self.root/"model.json").write_text('{"asset":"assembly.glb"}')
        data=dict(file=dict(path="assembly.glb",asset=asset.name,before=None,sha256=w.sha(asset)),
                  blend=src.name,src=w.sha(src),check=dict(width=390,height=844,
                  steps=[dict(op="scene",selector="#viewer",object="Lid",framed=True)]))
        image=self.home/"proof.png"
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            web_cli.cli(["publish-model","test",json.dumps(data),str(image)],self.runid,lambda q:w.dispatch(self.db.path,q),json.loads)
        r=json.loads(out.getvalue())["result"]
        self.assertTrue(r["exports"][0]["fresh"])
        self.assertTrue(r["performance"]["scene"]["triangles"])
        self.assertEqual(r["sha256"],w.sha(image))
        self.assertTrue(any(n["path"]=="/assembly.glb" for n in r["network"]))
        self.assertEqual(self.send("overview")["audit"]["last_check"]["id"],"test-view")
        src.write_bytes(b"new source")
        with self.assertRaises(ValueError):w.review_scope(self.home,"task",["test-view"])


class Delivery(unittest.TestCase):
    @unittest.skipUnless(shutil.which("git"),"requires git")
    def test_local_remote(self):
        import web_git as git
        with tempfile.TemporaryDirectory() as tmp:
            parent=Path(tmp).resolve()
            bare=parent/"remote.git"
            first,second=parent/"clone1",parent/"clone2"
            run=git.invoke
            run(parent,"init","--bare","-b","main",str(bare))
            url=bare.as_posix()
            run(parent,"clone",url,str(first))
            def identity(root):
                run(root,"config","user.name","Studio Test")
                run(root,"config","user.email","test@localhost")
            identity(first)
            (first/"index.html").write_text("initial")
            run(first,"add","index.html")
            run(first,"commit","-m","initial")
            run(first,"push","origin","main")
            url=run(first,"remote","get-url","origin")
            run(parent,"clone",url,str(second))
            identity(second)
            def change(root,text):
                old=git.inspect(root)
                (root/"index.html").write_text(text)
                run(root,"add","index.html")
                return git.commit(root,"main",old["head"],text)["head"]
            a=change(first,"a")
            b=change(second,"b")
            def lost(root,*args,**kw):
                result=run(root,*args,**kw)
                if args[0]=="push":raise ValueError("reply lost")
                return result
            with patch.object(git,"invoke",lost):
                self.assertTrue(git.publish(first,url,"main",a)["confirmed"])
            with self.assertRaises(ValueError):git.publish(second,url,"main",b)
            self.assertEqual(git.remote(first,url,"main"),a)
            self.assertTrue(git.publish(first,url,"main",a)["confirmed"])
            # Non-bare Git denies updates to its checked-out branch by default.
            run(first,"config","receive.denyCurrentBranch","refuse")
            third=parent/"third"
            run(parent,"clone",first.as_posix(),str(third))
            identity(third)
            changed=change(third,"must stay local")
            denied=git.publish(third,run(third,"remote","get-url","origin"),"main",changed)
            self.assertFalse(denied["confirmed"])
            self.assertTrue(denied["unchanged"])
            self.assertEqual(git.inspect(first)["head"],a)
            self.assertEqual(git.inspect(third)["head"],changed)
            (third/"model.json").write_text('{"asset":"./missing.glb"}')
            items=git.inspect(third)["files"]
            tree=git.stage(third,"main",changed,items)["tree"]
            with self.assertRaises(ValueError):git.commit(third,"main",changed,"stale","bad")
            latest=git.commit(third,"main",changed,"test missing asset",tree)
            with self.assertRaisesRegex(ValueError,"Модель"):git.preflight(third,latest["head"])
            with patch.object(git,"invoke") as mock:
                with self.assertRaises(ValueError):git.clone(parent,"https://example.com/test/r",parent/"x")
                mock.assert_not_called()

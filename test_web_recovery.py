"""Crash the disposable worker only, then resume its actual job database."""
import json,os,subprocess,sys,time,tempfile,unittest
from pathlib import Path
import web_project as web,work

CHILD="""
import sys,os,json,time
from pathlib import Path
import web_project as web
q=json.load(sys.stdin)
original=web.replace
def interrupted(path,*args):
    original(path,*args)
    if path.name=='main.js':os._exit(73)
web.replace=interrupted
web.dispatch(Path(sys.argv[1]),q)
time.sleep(10)
"""

class Recovery(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.ws=Path(t.name).resolve()
        self.db=work.Journal(self.ws/"projects.sqlite3")
        self.root=Path(web.desktop(self.ws,dict(op="new"))["root"])
        self.cfg=dict(root=str(self.root),edit=True,input=True)
        spec=dict(task="Web access",save=True,mode="edit",history=True,webProject=dict(blender=True))
        self.runid="9"*32
        self.db.dispatch(dict(op="begin",id="sample",spec=spec,run=self.runid))
        web.grant(self.ws,"sample",self.cfg,spec)

    def call(self,action,job=None,**params):
        return web.dispatch(self.db.path,dict(run=self.runid,action=action,job=job,params=params))

    def wait(self,job):
        for _ in range(850):
            r=self.call("status",job)
            if r["state"]!="running":return r
            time.sleep(.1)
        self.fail("job deadline")

    def crash(self,full=False):
        p=self.root/"main.js"
        files=[dict(path="main.js",before=web.sha(p),text="committed")]
        if not full:files.append(dict(path="more.js",before=None,text="next"))
        payload=dict(run=self.runid,action="apply",job="one",params=dict(files=files))
        child=subprocess.run([sys.executable,"-B","-c",CHILD,str(self.db.path)],input=json.dumps(payload),text=True,timeout=15)
        self.assertEqual(child.returncode,73)
        self.assertEqual(p.read_text(),"committed")
        return p

    def test_partial(self):
        p=self.root/"main.js"
        saved=p.read_bytes()
        self.crash()
        r=self.call("status","one")
        self.assertTrue(r["result"]["restored"])
        self.assertEqual(r["result"]["diagnosis"]["category"],"interrupted")
        self.assertEqual(p.read_bytes(),saved)
        self.assertFalse((self.root/"more.js").exists())

    def test_finished(self):
        p=self.crash(True)
        r=self.call("status","one")
        self.assertTrue(r["result"]["recovered"])
        self.assertEqual(p.read_text(),"committed")

    def test_preserve_manual(self):
        p=self.crash()
        p.write_text("manual edit")
        result=self.call("status","one")["result"]
        self.assertEqual(result["conflicts"],["main.js"])
        self.assertEqual(result["diagnosis"]["category"],"conflict")
        self.assertEqual(p.read_text(),"manual edit")

    @unittest.skipUnless(os.name=="nt","Windows only")
    def test_junction(self):
        other=self.ws/"outside"
        other.mkdir()
        fixture=self.root/"linked"
        subprocess.run(["cmd.exe","/d","/c","mklink","/J",str(fixture),str(other)],check=True,capture_output=True)
        try:
            with self.assertRaises(ValueError):self.call("hash",path="linked/private.png")
        finally:fixture.rmdir()

    @unittest.skipUnless(os.name=="nt","Windows only")
    def test_locked(self):
        import ctypes
        p=self.root/"main.js"
        original=web.sha(p)
        kernel=ctypes.WinDLL("kernel32")
        kernel.CreateFileW.restype=ctypes.c_void_p
        handle=kernel.CreateFileW(str(p),0x80000000,1,None,3,0,None)
        self.assertNotEqual(handle,ctypes.c_void_p(-1).value)
        try:
            self.call("apply","locked",files=[dict(path="first.js",before=None,text="first"),dict(path="main.js",before=original,text="replacement")])
            self.assertEqual(self.wait("locked")["state"],"error")
            self.assertFalse((self.root/"first.js").exists())
        finally:kernel.CloseHandle(ctypes.c_void_p(handle))
        self.assertEqual(web.sha(p),original)

    @unittest.skipUnless(os.environ.get("STUDIO_TEST_GLB"),"GLB fixture required")
    def test_changed_source(self):
        import shutil
        folder=self.ws/"Projects"/"sample"
        folder.mkdir()
        source=folder/"Lamp.blend"
        source.write_bytes(b"synthetic version")
        target=self.root/"lamp.glb"
        shutil.copyfile(os.environ["STUDIO_TEST_GLB"],target)
        self.call("link","bind",blend=source.name,path=target.name,src=web.sha(source),asset=web.sha(target))
        self.assertEqual(self.wait("bind")["state"],"done")
        self.assertTrue(self.call("overview")["exports"][0]["fresh"])
        source.write_bytes(b"next version")
        self.assertFalse(self.call("overview")["exports"][0]["fresh"])
        with self.assertRaisesRegex(ValueError,"outdated"):web.review_scope(self.ws,"sample",["missing"])

    @unittest.skipUnless(os.environ.get("STUDIO_TEST_EDGE"),"Edge required")
    def test_range(self):
        (self.root/"index.html").write_text('<style>@media(min-width:414px) and (max-width:415px){#box{width:700px}}</style><div id="box">test</div>')
        self.call("check","range",steps=[dict(op="range",selector="#box",min=390,max=445)])
        r=self.wait("range")["result"]
        self.assertEqual(r["viewport"][0],414)
        self.assertEqual(r["steps"][0]["width"],414)

    @unittest.skipUnless(os.environ.get("STUDIO_TEST_ASSEMBLY") and os.environ.get("STUDIO_TEST_EDGE"),"Blender assembly required")
    def test_articulation(self):
        import shutil
        web.starter(self.root)
        base=Path(os.environ["STUDIO_TEST_ASSEMBLY"])
        for name in ("draco","base"):
            p=self.root/"assembly.glb"
            shutil.copyfile(base/(name+".glb"),p)
            (self.root/"model.json").write_text('{"asset":"assembly.glb"}')
            info=web.glb(p)
            self.assertEqual(info["validator"]["numErrors"],0)
            self.assertTrue(info["animations"])
            self.assertEqual(len(info["materials"]),2)
            self.assertEqual("KHR_draco_mesh_compression" in info["extensions"],name=="draco")
            def position(y):
                return dict(op="scene",selector="#viewer",object="Lid",position=[0,y,0],framed=True)
            move=lambda value:dict(op="fill",selector="#motion input",value=value)
            steps=[dict(op="state",selector="#viewer",attr="data-ready",value="true"),position(.5),move("500"),position(1.2),
                move("0"),position(.5),dict(op="reload"),dict(op="state",selector="#viewer",attr="data-ready",value="true"),position(.5)]
            self.call("check",name,steps=steps,width=390 if name=="draco" else 1280,height=844)
            r=self.wait(name)["result"]
            self.assertTrue(r["ok"],(r.get("issues"),[[o["matrix"][13] for o in x["scene"]["objects"] if o["name"]=="Lid"] for x in r["steps"] if "scene" in x]))

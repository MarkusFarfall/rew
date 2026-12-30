import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import web_environment as env
import web_project as web
import work


class Environment(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.ws=Path(temp.name).resolve()
        self.db=work.Journal(self.ws/"projects.sqlite3")
        self.root=Path(web.desktop(self.ws,dict(op="empty"))["root"])
        self.spec=dict(task="demo",save=True,mode="edit",history=True,webProject=dict(environment=True))
        self.runid="b"*32
        self.db.dispatch(dict(op="begin",id="demo",spec=self.spec,run=self.runid))
        self.grant=dict(root=str(self.root),edit=True,build=True,environment=True)
        self.addCleanup(web.close_static,self.root)

    def call(self,op,job=None,**params):
        return web.dispatch(self.db.path,dict(run=self.runid,action=op,job=job,params=params))

    def allow(self):
        web.grant(self.ws,"demo",self.grant,self.spec)

    def test_no_upgrade_by_agent(self):
        with self.assertRaises(ValueError):
            web.grant(self.ws,"demo",self.grant,dict(self.spec,webProject={}))
        web.grant(self.ws,"demo",dict(self.grant,environment=False),self.spec)
        self.assertFalse(self.call("overview")["environment"])
        for action in ("deps","run","server"):
            with self.assertRaisesRegex(ValueError,"disabled"):
                self.call(action,"x",environment=True)

    def command_grant(self):
        self.grant["commands"]=True
        self.spec["webProject"]["commands"]=True
        self.allow()

    def finish(self,job):
        for _ in range(240):
            result=self.call("status",job)
            if result["state"]!="running":return result
            time.sleep(.1)
        self.fail("command did not settle")

    def test_old_grants_do_not_gain_commands(self):
        with self.assertRaisesRegex(ValueError,"Confirm"):
            web.grant(self.ws,"demo",dict(self.grant,commands=True),self.spec)
        self.allow()
        self.assertFalse(self.call("overview")["commands"])
        with self.assertRaisesRegex(ValueError,"disabled"):
            self.call("exec","notallowed",argv=["node","-v"],commands=True)

    def test_command_subfolder(self):
        self.command_grant()
        (self.root/"My App").mkdir()
        arg="one & two | three"
        request=dict(argv=["node","-e","console.log(process.argv[1]);console.log(require('path').basename(process.cwd()))",arg],cwd="My App")
        self.call("exec","subdir",**request)
        result=self.finish("subdir")
        self.assertTrue(result["result"]["ok"],result)
        self.assertEqual(result["result"]["output"].splitlines(),[arg,"My App"])
        self.assertEqual(self.call("exec","subdir",**request),result)
        for path in ("../else","/tmp","C:/windows","..\\escape"):
            with self.assertRaises(ValueError):
                env.execute_tool(self.root,self.ws,dict(request,cwd=path),lambda:None)
        self.call("exec","failed",argv=["node","-e","console.log('token=private123');process.exit(8)"])
        result=self.finish("failed")["result"]
        self.assertEqual(result["code"],8)
        self.assertNotIn("private123",result["output"])

    def test_local_package(self):
        self.command_grant()
        (self.root/"package.json").write_text('{"private":true}')
        local=self.root/"local-lib"
        local.mkdir()
        (local/"package.json").write_text('{"name":"studio-local-test","version":"1.0.0"}')
        self.call("exec","dep",argv=["npm","install","./local-lib","--install-links","--offline","--no-fund","--no-audit","--ignore-scripts"])
        result=self.finish("dep")
        self.assertTrue(result["result"]["ok"],result)
        self.assertTrue((self.root/"node_modules/studio-local-test/package.json").is_file())

    def test_revoke_running_command(self):
        self.command_grant()
        self.call("exec","long",argv=["node","-e","require('fs').writeFileSync('started','1');setTimeout(()=>{},30000)"])
        for _ in range(50):
            if (self.root/"started").exists():break
            time.sleep(.1)
        self.assertTrue((self.root/"started").exists())
        web.desktop(self.ws,dict(op="revoke",id="demo"))
        time.sleep(1.5)
        self.allow()
        self.assertEqual(self.finish("long")["state"],"error")

    def test_invalid_package_and_flags(self):
        for name in ("--global","git+ssh://example.invalid","../folder","x@file:foo","a & b"):
            with self.assertRaises(ValueError):env.packages({"add":[name]},"add")
        self.assertEqual(env.packages(dict(add=["@react-three/fiber@9.8.2"]),"add"),["@react-three/fiber@9.8.2"])

    def test_revoked_before_desktop_claim(self):
        self.allow()
        self.call("server","queued")
        web.desktop(self.ws,dict(op="revoke",id="demo"))
        env.serve_pending(self.db.path)
        self.assertFalse(web.live_status(self.ws,self.root,{})["owned"])
        self.allow()
        self.assertEqual(self.call("status","queued")["state"],"error")

    def test_server_retry_and_duplicate(self):
        self.allow()
        (self.root/"index.html").write_text("test")
        self.call("server","start")
        env.serve_pending(self.db.path)
        first=self.call("status","start")
        self.assertTrue(first["result"]["running"])
        self.assertEqual(first,self.call("server","start"))
        with self.assertRaisesRegex(ValueError,"already used"):
            self.call("server","start",**{"action":"stop"})

    def test_template_refuses_existing_project(self):
        (self.root/"local.txt").write_text("keep")
        with self.assertRaisesRegex(ValueError,"empty project"):
            env.dependencies(self.root,self.ws/"backup",self.ws,dict(template="react"),lambda:None)
        self.assertEqual((self.root/"local.txt").read_text(),"keep")

    def test_concurrent_change(self):
        pkg=self.root/"package.json"
        pkg.write_text("{}")
        def fake(args,stage,tmp,timeout):
            pkg.write_text('{"name":"user"}')
            return dict(ok=True)
        with patch.object(env.runtime,"once",fake),patch.object(env.runtime,"npm_cli",return_value="npm"),patch.object(env.runtime,"node",return_value="node"):
            with self.assertRaisesRegex(ValueError,"Manifest changed"):
                env.dependencies(self.root,self.ws/"test",self.ws,{},lambda:None)
        self.assertEqual(json.loads(pkg.read_text()),{"name":"user"})
        self.assertFalse((self.root/"node_modules").exists())

    def test_interrupted_swap(self):
        self.allow()
        pkg=self.root/"package.json"
        pkg.write_text('{"name":"user"}')
        modules=self.root/"node_modules"
        modules.mkdir()
        (modules/"keep").write_text("user")
        code="""
import web_project as web, web_runtime as runtime,sys,os,time,json
from pathlib import Path
def fake(args,folder,tmp,timeout):
    (folder/"package.json").write_text('{"name":"changed"}')
    (folder/"package-lock.json").write_text('{}')
    (folder/"node_modules").mkdir()
    return dict(ok=True)
runtime.once=fake
runtime.node=lambda:"node"
runtime.npm_cli=lambda:"npm"
original=Path.rename
def interrupted(self,target):
    result=original(self,target)
    if target.name=='previous':os._exit(73)
    return result
Path.rename=interrupted
web.dispatch(Path(sys.argv[1]),dict(run='b'*32,job="swap",action="deps",params={}))
time.sleep(12)
"""
        p=subprocess.run([sys.executable,"-B","-c",code,str(self.db.path)],timeout=20)
        self.assertEqual(p.returncode,73)
        self.assertFalse(modules.exists())
        result=self.call("status","swap")
        self.assertTrue(result["result"]["restored"])
        self.assertEqual(json.loads(pkg.read_text()),{"name":"user"})
        self.assertFalse((self.root/"package-lock.json").exists())
        self.assertEqual((modules/"keep").read_text(),"user")
        self.assertEqual(self.call("deps","swap")["state"],"error")

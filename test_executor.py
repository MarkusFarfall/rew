import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parent/"desktop"))
from executor import Executor, HAIKU, RESERVE, capture, BeforeGeneration

SITE=dict(html='<main><h1>Demo</h1><button onclick="this.textContent=42">Go</button></main>',
          steps=[dict(op="click",selector="button"),dict(op="text",selector="button",value="42")])


def response(item=SITE,cost=238):
    return dict(content=[dict(type="text",text=json.dumps(item))],studio_cost=cost)


def check(*args):
    return dict(ok=True,documentStatus=200,pixels=dict(uniform=False))


class Runner(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        (self.root/"Projects").mkdir()
        self.routes=Mock()
        self.routes.status.return_value=dict(routes={HAIKU:["v2"]})
        self.send=self.routes.for_model.return_value
        self.send.return_value=response()
        self.r=Executor(self.root,self.routes,check)
        self.q=dict(op="start",model=HAIKU,limit=3,task="test",reserve=RESERVE,consent=True)

    def wait(self):
        self.r.worker.join(90)
        self.assertFalse(self.r.busy())
        return self.r.handle(dict(op="status"))["job"]

    def control(self,op,**kwargs):
        return self.r.handle(dict(op=op,id=self.r.job["id"],**kwargs))

    def test_permissions(self):
        for changes in [dict(consent=False),dict(model="other"),dict(limit=7),dict(limit=True),dict(reserve=1),dict(task="MCP-CONNECT key")]:
            with self.assertRaises(ValueError):self.r.handle(dict(self.q,**changes))
        self.send.assert_not_called()

    def test_pause_restart(self):
        started,release=threading.Event(),threading.Event()
        def send(body):
            started.set()
            release.wait(5)
            return response()
        self.send.side_effect=send
        self.r.handle(self.q)
        self.assertTrue(started.wait(3))
        self.control("pause")
        release.set()
        self.assertEqual(self.wait()["state"],"paused")
        self.r=Executor(self.root,self.routes,check)
        self.r.handle(dict(op="status"))
        self.control("resume")
        j=self.wait()
        self.assertEqual((j["state"],j["spent"],self.send.call_count),("done",238,1))
        self.routes.for_model.assert_called_once_with(HAIKU,allow_backup=False)

    def test_cancel(self):
        entered,release=threading.Event(),threading.Event()
        def send(body):
            entered.set()
            release.wait(5)
            return response()
        self.send.side_effect=send
        self.r.handle(self.q)
        self.assertTrue(entered.wait(3))
        self.control("cancel")
        release.set()
        self.assertEqual(self.wait()["state"],"cancelled")
        self.assertFalse(list((self.root/"Projects").iterdir()))
        with self.assertRaises(ValueError):self.control("resume")

    def test_unknown_cost(self):
        self.send.side_effect=TimeoutError()
        self.r.handle(self.q)
        self.assertEqual(self.wait()["state"],"unknown")
        with self.assertRaises(ValueError):self.control("resume")
        self.r.store(state="calling")
        restarted=Executor(self.root,self.routes,check)
        self.assertEqual(restarted.handle({"op":"status"})["job"]["held"],RESERVE)
        self.assertEqual(restarted.job["state"],"unknown")
        self.assertEqual(self.send.call_count,1)

    def test_clarify(self):
        self.send.side_effect=[response({"ask":"Цвет?"}),response()]
        self.r.handle(self.q)
        self.assertEqual(self.wait()["state"],"question")
        self.control("resume",answer="синий")
        self.assertEqual(self.wait()["state"],"done")
        self.assertIn("синий",self.send.call_args.args[0]["messages"][0]["content"])

    def test_conflict(self):
        self.r.probe=Mock(side_effect=OSError())
        self.r.handle(self.q)
        j=self.wait()
        self.assertEqual(j["state"],"paused")
        p=Path(j["path"])/"index.html"
        p.write_text("manual")
        self.control("resume")
        self.assertEqual(self.wait()["state"],"conflict")
        self.assertEqual(p.read_text(),"manual")
        self.assertEqual(self.send.call_count,1)

    def test_manual_deletion(self):
        self.r.probe=Mock(side_effect=OSError())
        self.r.handle(self.q)
        j=self.wait()
        p=Path(j["path"])/"index.html"
        p.unlink()
        self.control("resume")
        self.assertEqual(self.wait()["state"],"conflict")
        self.assertFalse(p.exists())

    def test_limit_and_preflight(self):
        self.send.side_effect=[BeforeGeneration(),response()]
        self.r.probe=Mock(return_value=dict(ok=False))
        self.r.handle(dict(self.q,limit=1))
        self.assertEqual(self.wait()["used"],0)
        self.control("resume")
        self.assertEqual(self.wait()["state"],"exhausted")
        self.assertEqual(self.send.call_count,2)

    def test_unknown_usage(self):
        self.send.return_value=response(cost=None)
        self.r.handle(self.q)
        j=self.wait()
        self.assertEqual((j["state"],j["held"],j["spent"],j["charges"]),("unknown",RESERVE,0,[None]))
        self.assertFalse(list((self.root/"Projects").iterdir()))

    def test_restart_after_write(self):
        self.r.probe=Mock(side_effect=OSError())
        self.r.handle(self.q)
        self.assertEqual(self.wait()["state"],"paused")
        self.r.store(state="checking")
        self.r=Executor(self.root,self.routes,check)
        self.assertEqual(self.r.handle({"op":"status"})["job"]["state"],"paused")
        self.control("resume")
        j=self.wait()
        self.assertEqual((j["state"],j["charges"]),("done",[238]))
        self.assertEqual(self.send.call_count,1)

    def test_reject_shell_and_extra_tools(self):
        self.send.return_value=response(dict(html="<p>hello</p>",steps=[dict(op="exec",selector="p")]))
        self.r.handle(self.q)
        self.assertEqual(self.wait()["state"],"invalid")
        self.assertFalse(list((self.root/"Projects").iterdir()))

    def test_real_routes_no_fallback(self):
        from api_routes import Routes
        from companion import GLM
        from urllib.error import HTTPError
        def vault(q):
            return "saved" if q["action"]=="nyx_status" else q["slot"]
        send=Mock(side_effect=HTTPError("https://example.invalid",429,"limit",{},None))
        routes=Routes(self.root,vault,probe=lambda token:{HAIKU,"glm-5.4"} if token=="v2" else {GLM},send=send)
        routes.backup=True
        self.r=Executor(self.root,routes,check)
        self.r.handle(self.q)
        self.assertEqual(self.wait()["state"],"unknown")
        self.assertEqual(send.call_count,1)
        self.assertEqual(send.call_args.args[0],"v2")

    def test_user_scenario(self):
        steps=[dict(op="text",selector="output",value="99")]
        self.r.probe=Mock(return_value=dict(ok=False))
        self.r.handle(dict(self.q,requirements=steps,limit=1))
        self.assertEqual(self.wait()["state"],"exhausted")
        self.assertEqual(self.r.probe.call_args.args[2]["steps"],steps)

    def test_archive(self):
        self.r.handle(self.q)
        j=self.wait()
        p=Path(j["path"])/"index.html"
        self.assertEqual(self.r.handle(dict(op="history"))[0]["id"],j["id"])
        self.control("forget")
        self.assertTrue(p.exists())
        self.assertEqual(self.r.handle(dict(op="history")),[])

    def test_auto_route(self):
        from companion import GLM
        self.routes.status.return_value=dict(routes={HAIKU:["v2"],GLM:["v3"]})
        self.r.handle(dict(self.q,model="auto"))
        self.assertEqual(self.wait()["model"],GLM)
        self.r.handle(dict(self.q,model="auto",requirements=[dict(op="visible",selector="main")]))
        self.assertEqual(self.wait()["model"],HAIKU)

    def test_editor_permission_and_changed_scene(self):
        for editor in ("blender","unity","babylon"):
            q=dict(self.q,editor=editor,model="auto")
            with self.assertRaises(ValueError):self.r.handle(q)
            self.r.reader=Mock(side_effect=[{editor:{"name":"one"}},{editor:{"name":"two"}}])
            self.send.return_value=response({"report":"snapshot"})
            self.r.handle(dict(q,share=True))
            self.assertEqual(self.wait()["state"],"conflict")
            self.assertEqual(self.r.reader.call_count,2)

    def test_editor_resume_without_charge(self):
        self.r.reader=Mock(side_effect=[{"blender":{"count":2}},{"blender":{"status":"unavailable"}},{"blender":{"count":2}}])
        self.send.return_value=response({"report":"two objects"})
        self.r.handle(dict(self.q,editor="blender",share=True))
        self.assertEqual(self.wait()["state"],"paused")
        self.control("resume")
        self.assertEqual(self.wait()["note"],"two objects")
        self.assertEqual(self.send.call_count,1)

    def test_web_reject_unbound(self):
        for args in [dict(),dict(share=True),dict(share=True,requirements=[dict(op="click",selector="p")])]:
            with self.assertRaises(ValueError):
                self.r.handle(dict(self.q,project="x",file="main.js",**args))
        self.send.assert_not_called()

    def test_stalled(self):
        self.r.probe=Mock(return_value=dict(ok=False))
        self.r.handle(self.q)
        self.assertEqual(self.wait()["state"],"paused")
        self.assertEqual(self.send.call_count,2)

    @unittest.skipUnless(os.environ.get("STUDIO_TEST_EDGE"),"Edge required")
    def test_real_edge(self):
        self.r.probe=capture
        broken=dict(SITE,html=SITE["html"].replace("=42","=41"))
        self.send.side_effect=[response(broken),response()]
        self.r.handle(self.q)
        j=self.wait()
        self.assertEqual(j["state"],"done",j)
        self.assertEqual(j["used"],2)
        self.assertTrue(all(c["ok"] for c in j["checks"]))
        self.assertEqual(len(list((self.root/"Projects").glob("*/index.html"))),2)

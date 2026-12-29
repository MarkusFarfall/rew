import io
import json
import sys
import time
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import Mock, patch
import work, sessions, dialog

sys.path.insert(0, str(Path(__file__).parent / "desktop"))
from api_routes import Routes, GLM, HAIKU
from companion import request, BeforeGeneration


class Routing(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.slots = {}
        self.send = Mock(return_value={"content":[]})
        self.routes = Routes(self.path, self.vault, lambda k: {HAIKU, GLM if k.endswith("3") else "glm-5.3"}, self.send)

    def vault(self,q):
        g = q["slot"]
        if q["action"] == "nyx_read":return self.slots.get(g,"")
        if q["action"] == "nyx_status":return "saved" if g in self.slots else "empty"
        if q["action"] == "nyx_delete":return self.slots.pop(g,None)
        self.slots[g]=q["key"]

    def connect(self):
        for group in ("v2","v3"):
            self.routes.verify(dict(slot=group,key="mock-test-key-"+group))

    def test_planner_errors_keep_stage_diagnostics_without_retry(self):
        self.connect()
        for err,expected in [(TimeoutError("private"),"ожидания"),
                             (urllib.error.HTTPError("url",429,"private",{},None),"429"),
                             (json.JSONDecodeError("private","",0),"повреждённый")]:
            self.send.reset_mock()
            self.send.side_effect=err
            ticket=self.routes.handle(dict(op="plan",body=dict(model=HAIKU,max_tokens=1350)))
            for _ in range(100):
                result=self.routes.handle(dict(op="poll",**ticket))
                if not result.get("busy"):
                    break
                time.sleep(.01)
            self.assertIn(expected,result["error"])
            self.assertNotIn("private",result["error"])
            self.send.assert_called_once()

    def test_method_only_in_second_stage(self):
        self.connect()
        for n,model in enumerate((HAIKU,GLM)):
            for stage in (1,2):
                system=f"Stage {stage}. Return exactly one JSON object"
                body=dict(model=model,max_tokens=8192 if stage==2 else 1350,system=system)
                self.routes.plan(body)
                sent=self.send.call_args.args[1]
                self.assertEqual(body["system"],system)
                self.assertEqual(self.send.call_count,2*n+stage)
                self.assertEqual("observable failure" in sent["system"],stage==2)
                self.assertTrue(sent["system"].endswith("Return exactly one JSON object"))

    def test_plan_precedes_production_in_both_contracts(self):
        schema='Return exactly one JSON object. {"production":{"text":"","checks":""},"plan":{"goal":""}}'
        body=dict(system="Stage 2. "+schema,messages=[dict(role="user",content=json.dumps(dict(task="hi",output_contract=schema)))])
        changed=self.routes._brief_request(body)
        contract=json.loads(changed["messages"][0]["content"])["output_contract"]
        self.assertTrue(changed["system"].endswith(contract))
        self.assertLess(contract.index('"plan"'),contract.index('"production"'))
        self.assertIn('"scope"',contract)
        self.assertIn('blender detail',changed["system"])
        self.assertEqual(json.loads(body["messages"][0]["content"])["output_contract"],schema)

    def test_read_only_plan_and_conditional_edit_guidance(self):
        for editor,mode in (("unity","audit"),("both","edit"),("blender","create"),("babylon","edit")):
            schema='Return exactly one JSON object. {"plan":{"goal":""}}'
            payload=dict(editor=editor,mode=mode,task="Сохрани задание",output_contract=schema,
                         library=[["x",editor,"topic","method","unrelated test"]])
            body=dict(system="Stage 2. play games. "+schema,messages=[dict(role="user",content=json.dumps(payload))])
            changed=Routes._brief_request(body)
            data=json.loads(changed["messages"][0]["content"])
            self.assertEqual(data["task"],payload["task"])
            self.assertEqual(data["library"][0][3],"method")
            self.assertEqual("unrelated test" in data["library"][0],mode=="create")
            self.assertEqual("static evidence only" in changed["system"],mode=="audit")
            self.assertEqual("play games" in changed["system"],mode!="audit")
            self.assertEqual("blender detail" in data["output_contract"],editor in ("blender","both"))
            self.assertEqual("exact original sequence" in data["output_contract"],editor in ("babylon","both"))

    def test_migration(self):
        self.slots["legacy"]="mock-test-key-v2"
        self.routes.verify(dict(slot="legacy"))
        self.assertEqual(list(self.slots),["v2"])
        self.assertNotIn("mock-test",json.dumps(self.routes.status()))
        with self.assertRaises(ValueError):
            self.routes.verify(dict(slot="v3",key="mock-test-key-v2"))
        with self.assertRaises(ValueError):self.routes.for_model(GLM)
        self.assertFalse(self.send.called)

    def test_isolation(self):
        self.connect()
        for model,group in [(GLM,"v3"),(HAIKU,"v2")]:
            result=request(self.routes.for_model(model),dict(model=model))
            self.assertEqual(result["route"],group)
            self.assertEqual(self.send.call_args.args[0],self.slots[group])
        with self.assertRaises(ValueError):
            self.routes.configure(dict(model=HAIKU,group="v3",backup=True))
        self.routes.configure(dict(backup=True))
        again=Routes(self.path,self.vault)
        self.assertEqual(again.status()["routes"][HAIKU],["v2"])
        self.assertNotIn("mock-test",again.path.read_text("utf8"))
        pending=again.for_model(HAIKU)
        again.handle(dict(op="delete",slot="v2"))
        with self.assertRaises(BeforeGeneration):pending(dict(model=HAIKU))

    def test_price_guard(self):
        self.connect()
        for model in ("glm-5.4","glm-5.3","gpt-6-luna"):
            with self.assertRaises(ValueError):self.routes.for_model(model)
        self.routes.configure(dict(backup=True))
        self.routes.probe=lambda key:{HAIKU, GLM}
        with self.assertRaises(BeforeGeneration):self.routes.for_model(HAIKU)(dict(model=HAIKU))
        self.send.assert_not_called()
        self.routes.handle(dict(op="delete",slot="v2"))
        with self.assertRaises(ValueError):self.routes.for_model(HAIKU)
        self.assertFalse(self.routes.status()["backup"])

    def test_auto_slot(self):
        self.assertEqual(self.routes.verify(dict(slot="auto",key="mock-test-key-v3"))["group"],"v3")
        with self.assertRaises(ValueError):self.routes.verify(dict(slot="auto",key="mock-other-key-v3"))
        self.assertEqual(self.slots["v3"],"mock-test-key-v3")
        self.assertEqual(self.routes.verify(dict(slot="auto",key="mock-test-key-v2"))["group"],"v2")
        self.routes.probe=lambda key:{HAIKU}
        with self.assertRaises(ValueError):self.routes.for_model("glm-5.4")
        with self.assertRaises(BeforeGeneration):self.routes.for_model(GLM)({"model":GLM})
        self.send.assert_not_called()

    def test_old_settings_cannot_enable_backup(self):
        self.connect()
        self.routes.path.write_text(json.dumps({HAIKU:"v3","backup":True}))
        route=Routes(self.path,self.vault)
        self.assertFalse(route.status()["backup"])
        self.assertEqual(route.status()["routes"][HAIKU],["v2"])

    def test_charge_uses_actual_model(self):
        self.connect()
        self.routes.configure(dict(backup=True))
        self.send.side_effect=[urllib.error.HTTPError("",404,"",{},None),
                               {"usage":dict(input_tokens=1000,output_tokens=200)}]
        result=self.routes.for_model(HAIKU)(dict(model=HAIKU))
        self.assertEqual(result["studio_cost"],250)
        self.assertEqual(result["studio_model"],GLM)
        self.assertEqual(self.send.call_args.args[1]["model"],GLM)
        self.assertEqual(self.routes.status()["events"][0]["cost"],250)

    def test_reserve(self):
        self.connect()
        for code,body,enabled,expected in [(404,b"",False,1),(404,b"",True,2),
                (403,b"Specific routing is not available",True,2),(403,b"access denied",True,1),
                (401,b"",True,1),(402,b"",True,1),(429,b"",True,1),(502,b"",True,1),(0,b"",True,1)]:
            self.routes.configure(dict(backup=enabled))
            self.send.reset_mock()
            self.send.side_effect=[urllib.error.HTTPError("",code,"",{},io.BytesIO(body)) if code else TimeoutError(),{}]
            send=self.routes.for_model(HAIKU)
            if expected==2:
                self.assertEqual(send(dict(model=HAIKU))["route"],"v3")
            else:
                with self.assertRaises(OSError):send(dict(model=HAIKU))
            self.assertEqual(self.send.call_count,expected)

    def test_detailed_planner(self):
        from companion import response_timeout
        self.connect()
        self.send.return_value={"content":[{"type":"text","text":"ok"}],"usage":{"output_tokens":2}}
        body=dict(model=GLM,max_tokens=8192,messages=[dict(role="user",content="brief")])
        self.assertEqual(self.routes.plan(body)["route"],"v3")
        self.assertEqual(response_timeout(body,60),210)
        with self.assertRaises(ValueError):
            self.routes.plan(dict(body,max_tokens=8193))

    def test_planner(self):
        self.connect()
        self.send.return_value={"content":[{"type":"text","text":"ok"}],"usage":{"output_tokens":2}}
        result=self.routes.handle(dict(op="plan",body=dict(model=GLM,max_tokens=1350)))
        for _ in range(100):
            reply=self.routes.handle(dict(op="poll",**result))
            if not reply.get("busy"):break
            time.sleep(.01)
        self.assertEqual(reply["data"]["route"],"v3")
        self.assertNotIn("mock-test",str(reply))


class Continuity(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"test.sqlite"
        self.j=work.Journal(self.path)
        self.run="a"*32
        p=patch.object(sessions,"STUDIO_APPROVAL",True)
        p.start()
        self.addCleanup(p.stop)
        self.rev=self.j.dispatch(dict(op="begin",id="task",run=self.run,spec=dict(task="two tasks",history=True)))["rev"]
        self.plan=[dict(text="a",state="doing"),dict(text="b",state="todo")]
    def mark(self,n,op="mark",verified="one"):
        r=self.j.dispatch(dict(op=op,id="task",rev=self.rev,run=self.run,update=str(n)*32,
              data=dict(verified=verified,next="two",plan=self.plan)))
        self.rev=r["rev"]
        return r
    def test_coverage(self):
        import task_review
        from companion import connection
        with connection(self.path) as db:
            data=dict(task="1. Door\n2. Window",plan=[dict(text="door",state="doing",covers=["r1"])])
            self.assertEqual(task_review.requests(db,"task",data),[dict(id="r2",text="Window")])
            dialog.insert(db,"task",dict(kind="change",text="Carpet",nonce="d"*24))
            refs=task_review.requests(db,"task",data)
            self.assertEqual(refs[-1]["text"],"Carpet")
            data["plan"][0]["covers"].append(refs[-1]["id"])
            self.assertEqual(len(task_review.requests(db,"task",data)),1)
    def test_repeat(self):
        self.mark(1)
        self.assertNotIn("checklist_review",self.mark(2))
        self.assertIn("Three identical",self.mark(3)["checklist_review"]["advice"])
        self.assertNotIn("checklist_review",self.mark(4,verified="progress"))
        self.plan[0].update(state="done",evidence="test passed")
        r=self.mark(5,op="finish")
        self.assertEqual(r["data"]["state"],"active")
        self.assertEqual(r["checklist_review"]["open"],["b"])
        self.assertNotIn("no_evidence",r["checklist_review"])
    def test_resume(self):
        self.mark(1)
        self.plan=[dict(text="b",state="done")]
        r=self.mark(2,op="finish")
        self.assertEqual(r["checklist_review"]["removed"],["a"])
        self.assertEqual(r["checklist_review"]["no_evidence"],["b"])
        resumed=self.j.dispatch(dict(op="resume",id="task",run="b"*32))
        self.assertEqual(resumed["handoff"]["memory"]["continuity"]["done"],1)
        self.assertEqual(dialog.studio(self.path,dict(id="task"))["continuity"]["total"],1)

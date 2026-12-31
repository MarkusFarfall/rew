import io
import json
import unittest
from unittest.mock import Mock
from contextlib import redirect_stdout
import qa_checks as qa
import sessions
from test_critic import Base,reply

def observation(n=1):
    return dict(scene='assembly',ms=12,checked=8,objects=5,total=n,partial=[],
        findings=[[0,"contour","Panel","",3]] if n else [],
        section=[dict(axis="X",at=1,objects=["Panel","Edge"],a=[[0,0,70,30]],b=[[0,4,-30,70]])] if n else [])

class Measurements(Base):
    def receipt(self,editor="blender",scan=None,fake=False,failed=False):
        program="return 1" if scan is None or fake else qa.CODE[editor]
        body=dict(method="tools/call",params=dict(name=qa.TOOLS[editor].split(".")[1],arguments=dict(code=program)))
        rid=sessions.record(self.journal,self.run_id,editor,json.dumps(body).encode())
        output="STUDIO_QA "+json.dumps(scan) if scan else "ordinary result"
        if editor=="unity":output=json.dumps(dict(success=True,data=dict(result=output)))
        response=dict(result=dict(content=[dict(type="text",text=output)]))
        sessions.settle(self.journal,rid,json.dumps(response).encode(),502 if failed else 200,True)
        return response['result']

    def scope(self,**kw):
        q=dict(op="summary",technical_scope=True,id="room",rev=self.rev,run=self.run_id)
        return self.journal.dispatch({**q,**kw})["probe"]

    def test_defer_then_verify_on_same_receipt(self):
        self.receipt(scan=observation())
        d=self.mark(op="finish")["data"]
        self.assertNotIn("close_request",d)
        key,=d["review_required"]
        check=dict(id=key,target="Panel",state="verified",evidence="checked")
        self.assertIn("review_required",self.mark(op="finish",quality_checks=[check])["data"])
        check.update(evidence="Panel is the deliberately overlapping guide, excluded from export.")
        d=self.mark(op="finish",quality_checks=[check])["data"]
        self.assertEqual(d["close_request"],"finish")
        self.assertFalse(qa.needs_review(d["technical"]["blender"]))
        self.receipt(scan=observation())
        d=self.mark(op="finish",quality_checks=[check])["data"]
        self.assertNotIn(key,d["review_required"])
        self.assertEqual(d["technical"]["blender"]["delta"]["repeated"],1)
        self.receipt(scan=observation(0))
        d=self.mark(op="finish")["data"]
        self.assertEqual(d["close_request"],"finish")
        self.assertEqual(d["technical"]["blender"]["delta"]["absent"],1)

    def test_partial_cannot_silently_clear(self):
        self.receipt(scan=observation())
        self.mark()
        self.receipt(scan=dict(observation(0),partial=["dense-pair"]))
        d=self.mark(op="finish")["data"]
        self.assertIn("Panel",str(qa.concise(d)["blender"]["review"]))
        self.assertIn("review_required",d)
        self.assertEqual(self.mark(op="block")["data"]["close_request"],"block")

    def test_ui_priority_and_unnamed_scene(self):
        scan=dict(observation(3),mode="Edit",receipt=3,findings=[
            [0,"penetration","Body","Ground",5],[1,"ui-outside","Buy","Shop",20],[1,"no-events","","",1]])
        d=dict(task="Unity меню магазина, кнопка покупки",technical=dict(unity=scan))
        qa.evaluate(d)
        info=qa.concise(d)["unity"]
        self.assertEqual(info["focus"],"ui")
        self.assertEqual(info["inspect"][0][1],"ui-outside")
        self.assertEqual(len(qa.outstanding(d)),2)
        d["quality_checks"]=[dict(id=k,state="verified",evidence="Buy is in a scroll view. no-events is created during startup.") for k in qa.outstanding(d)]
        qa.evaluate(d)
        self.assertFalse(qa.outstanding(d))
        self.assertEqual(qa.focus(dict(task="Сохранение инвентаря"),"unity"),"state")
        self.assertEqual(qa.focus(dict(task="Анимация зверя"),"blender"),"motion")

    def test_ui_dedup_and_mixed_model_focus(self):
        fault=[1,"button-raycast","Item","Canvas",1]
        d=dict(task="UI кнопки",technical=dict(unity=dict(receipt=4,findings=[fault,fault])))
        qa.evaluate(d)
        self.assertEqual(len(qa.outstanding(d)),1)
        self.assertEqual(qa.focus(dict(task="Сделай модель с текстурами"),"blender"),"geometry")
        self.assertEqual(qa.focus(dict(task="Исправь материал на стене"),"blender"),"surface")

    def test_mismatched_claim_requires_new_observation(self):
        check=dict(id="balance",target="Buy",state="verified",evidence="checked",
                   comparisons=[dict(label="coins",expected=1,actual=2)])
        out=self.mark(op="finish",quality_checks=[check])["data"]
        self.assertEqual(out["review_required"],["balance"])
        check["comparisons"][0]["actual"]=1
        self.assertEqual(self.mark(op="finish",quality_checks=[check])["data"]["close_request"],"finish")

    def test_autoscan_without_mark(self):
        self.receipt(scan=observation())
        out=self.journal.dispatch(dict(id="room",op="handoff"))
        self.assertEqual(out["rev"],self.rev)
        scan=out["handoff"]["memory"]["recovery"]["scans"]["blender"]
        self.assertFalse(scan["stale"])
        self.assertEqual(scan["inspect"][0][2],"Panel")
        self.receipt()
        self.assertTrue(self.journal.dispatch(dict(id="room",op="summary"))["recovery"]["scans"]["blender"]["stale"])

    def test_session_safety(self):
        for mode,backup in (("edit",True),("analysis",False)):
            x=self.journal.dispatch(dict(op="begin",id="test"+mode,run=("b" if backup else "c")*32,
                    spec=dict(mode=mode,engine="unity",history=True,task="Unity UI",backup=True,save=True)))
            self.assertEqual(bool(x.get("local_safety",{}).get("backup")),backup)

    def test_bound_zip_over_http(self):
        import bridge_proxy,dialog,http.server,threading,subprocess,zipfile,sys,os
        from pathlib import Path
        from unittest.mock import patch
        requests=[]
        class Editor(http.server.BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                payload=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if payload["method"]=="tools/call":
                    requests.append(payload["params"]["arguments"]["code"])
                result={"content":[{"type":"text","text":"STUDIO_QA "+json.dumps(observation())}]}
                raw=json.dumps(dict(id=payload.get("id"),result=result)).encode()
                self.send_response(200)
                self.send_header("Content-Length",str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
        class Proxy(bridge_proxy.BridgeHandler):
            cfg={"token":"test-only","blender_url":"http://127.0.0.1:8000"}
        upstream=http.server.ThreadingHTTPServer(("127.0.0.1",0),Editor)
        proxy=bridge_proxy.BridgeServer(("127.0.0.1",0),Proxy)
        proxy.journal=self.journal
        for server in (upstream,proxy):
            threading.Thread(target=server.serve_forever,daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        dialog.studio(self.db,dict(id="room",binding=dict(backend="blender",port=upstream.server_port,target=r"D:\Work\A.blend")))
        self.receipt()
        agent=self.root/"client"
        with zipfile.ZipFile(Path(__file__).with_name("mcp-agent-v12.24.zip")) as bundle:
            bundle.extractall(agent)
        (agent/".task-session.json").write_text(json.dumps(dict(id="room",run=self.run_id,rev=self.rev)))
        code="import mcp;mcp.load_env=lambda:('http://127.0.0.1:%s','test-only');mcp.run('session',['mark','{}'])" % proxy.server_port
        code=code.replace("{}",json.dumps(dict(verified="measured",next="inspect")))
        with patch.object(bridge_proxy,"log"):
            done=subprocess.run([sys.executable,"-c",code],cwd=agent,text=True,encoding="utf8",
                env={**os.environ,"PYTHONUTF8":"1","NO_PROXY":"127.0.0.1"},timeout=25,capture_output=True)
        self.assertEqual(done.returncode,0,done.stderr)
        self.assertEqual(len(requests),1,done.stderr)
        self.assertIn("Bridge: different blend file",requests[0])
        self.assertEqual(json.loads(done.stdout)["technical"]["blender"]["inspect"][0][2],"Panel")

        # Fresh extracted client resumes a task and edits without an explicit mark.
        (agent/".task-session.json").unlink()
        (agent/"edit.py").write_text("obj.location = (1,2,3)",encoding="utf8")
        script=("import mcp;mcp.load_env=lambda:('http://127.0.0.1:%s','test-only');"
                "mcp.run('session',['resume','room','--brief']);mcp.run('blender',['run','edit.py'])")%proxy.server_port
        with patch.object(bridge_proxy,"log"):
            automatic=subprocess.run([sys.executable,"-c",script],cwd=agent,text=True,encoding="utf8",
                env={**os.environ,"PYTHONUTF8":"1","NO_PROXY":"127.0.0.1"},timeout=25,capture_output=True)
        self.assertEqual(automatic.returncode,0,automatic.stderr)
        self.assertEqual(len(requests),3,automatic.stderr)
        self.assertIn("obj.location",requests[1])
        self.assertIn("STUDIO_QA",requests[2])
        summary=self.journal.dispatch(dict(op="summary",id="room"))
        self.assertIn("Panel",str(summary["recovery"]["scans"]["blender"]))

    def test_auto_end_to_end(self):
        self.assertEqual(self.scope(),[])
        self.receipt()
        self.assertEqual(self.scope(),["blender"])
        self.assertEqual(self.scope(run="d"*32),[])
        self.assertEqual(self.scope(rev=0),[])
        ws=Mock()
        ws.blender_code.side_effect=lambda code:self.receipt(scan=observation())
        local=dict(id="room",run=self.run_id,rev=self.rev)
        self.assertFalse(qa.automatic(local,self.journal.dispatch,ws,"",lambda r:False))
        ws.blender_code.assert_called_once_with(qa.CODE["blender"])
        self.assertEqual(self.scope(),[])
        result=self.mark(self.renders(1))
        self.assertEqual(result['data']['technical']['blender']['total'],1)
        self.assertIn("P0",str(result["checklist_review"]))
        sent=self.check()
        self.assertIn("Локальная диагностика",self.sent_text(sent))
        self.assertIn("схема локального сечения",self.sent_text(sent))
        self.assertEqual(len(sent.call_args.args[1]["messages"][0]["content"]),3)
        self.assertEqual(self.panel()["technical"]["blender"]["findings"][0][2],"Panel")
        again=self.mark(technical={"blender":observation(0)})
        self.assertEqual(again['data']['technical'],result['data']['technical'])
        hand=self.journal.dispatch(dict(op="handoff",id="room"))
        self.assertEqual(hand["handoff"]["memory"]["technical"]["blender"]["total"],1)

    def test_stale_partial_and_clean(self):
        self.receipt(scan=observation())
        old=self.mark()
        self.receipt(failed=True,scan=observation(0))
        self.assertTrue(self.mark()["data"]["technical"]["blender"]["stale"])
        self.receipt(scan=dict(observation(0),partial=["dense-pair"]))
        report=self.mark()["data"]["technical"]["blender"]
        self.assertEqual(report["previous"]["revision"],old["rev"])
        self.assertEqual(report["pending"][0][2],"Panel")
        self.receipt(scan=observation(0))
        report=self.mark()["data"]["technical"]["blender"]
        self.assertNotIn("pending",report)
        self.assertFalse(report.get("stale"))
        self.assertEqual(report["total"],0)

    def test_coverage_for_partial_retest(self):
        self.receipt(scan=dict(observation(),inventory="1"*64))
        self.mark()
        self.receipt(scan=dict(observation(0),inventory="1"*64,high_complete=True,partial=["pair-budget"]))
        self.assertNotIn("pending",self.mark()["data"]["technical"]["blender"])
        self.receipt(scan=dict(observation(),inventory="1"*64))
        self.mark()
        self.receipt(scan=dict(observation(0),inventory="2"*64,high_complete=True))
        self.assertTrue(self.mark()["data"]["technical"]["blender"]["pending"])

    def test_technical_timeout_is_bounded(self):
        from companion import response_timeout
        msg=[dict(type="text",text="Локальная диагностика на этапе"),dict(type="image")]
        self.assertEqual(response_timeout(dict(messages=[dict(content=msg)]),45),120)

    def test_wrong_code_wrong_run(self):
        self.receipt(scan=observation(),fake=True)
        self.assertTrue(self.mark()["data"]["technical"]["blender"]["stale"])
        self.receipt(scan=observation())
        self.mark()
        out=self.journal.dispatch(dict(op="resume",id="room",run="c"*32))
        self.assertTrue(out["data"]["technical"]["blender"]["stale"])
        self.assertEqual(self.scope(),[])

    def test_unity_failure_does_not_block(self):
        self.receipt("unity")
        ws=Mock()
        ws.call.side_effect=TimeoutError()
        self.assertEqual(qa.automatic(dict(id="room",run=self.run_id,rev=self.rev),self.journal.dispatch,ws,"",lambda r:False),["unity"])
        self.assertTrue(self.mark()["data"]["technical"]["unity"]["stale"])
        self.receipt("unity",dict(observation(0),mode="Edit"))
        self.assertEqual(self.mark()["data"]["technical"]["unity"]["mode"],"Edit")

    def test_sensitive_names_and_bad_output(self):
        raw=observation()
        raw["findings"][0][2]="api_key=private"
        self.receipt(scan=raw)
        self.assertNotIn("private",str(self.mark()["data"]))
        self.receipt(scan=dict(raw,section=[{"axis":"bad"}]))
        self.assertTrue(self.mark()["data"]["technical"]["blender"]["stale"])

if __name__=="__main__":unittest.main()

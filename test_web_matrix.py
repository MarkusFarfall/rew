import unittest,io,json,contextlib,tempfile,hashlib,base64
from pathlib import Path
import web_cli,mcp

class Matrix(unittest.TestCase):
    def call(self,send,*args):
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            web_cli.cli(list(args),"run",send,json.loads)
        return json.loads(out.getvalue())

    def test_history(self):
        self.assertEqual(self.call(lambda q:[],"history"),[])

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            self.call(lambda q:self.fail(),"matrix","m",'{"sizes":[[320,480],[320,480]]}')

    def test_duplicate_repair(self):
        jobs=[]
        def send(q):
            jobs.append(q["job"])
            return dict(state="done",result=dict(restored=True,issues=["drift"],ok=False))
        candidate=[dict(path="main.js",text="same")]
        with self.assertRaises(SystemExit):
            self.call(send,"repair","same",json.dumps(dict(candidates=[candidate,candidate],check={})),"unused.png")
        self.assertEqual(jobs,["same-try1"])

    def test_cache(self):
        calls=[]
        def send(q):
            calls.append(q["action"])
            if q["action"]=="image":
                return dict(bytes=3,data=base64.b64encode(b"png").decode())
            return dict(state="done",result=dict(ok=True,source_stamp="same",sha256=hashlib.sha256(b"png").hexdigest()))
        with tempfile.TemporaryDirectory() as folder:
            for _ in range(2):
                r=self.call(send,"matrix","m",'{"sizes":[[360,640],[800,600]]}',folder)
                self.assertEqual(r["web_checks"],["m-360x640","m-800x600"])
            self.assertEqual(calls.count("image"),2)

    def test_mixed(self):
        def send(q):
            return dict(state="done",result=dict(ok=True,source_stamp=q["job"]))
        with self.assertRaises(SystemExit):
            self.call(send,"matrix","m","{}")

    def test_connection(self):
        url="https://bridge.example"
        token="a"*32
        payload=url+" "+token
        line="MCP-WEB-V1 "+payload+" "+hashlib.sha256(payload.encode()).hexdigest()[:12]
        self.assertEqual(mcp.parse_connection(line),(url,token))
        for bad in (token[:17],"b"*32):
            with self.assertRaises(mcp.BridgeError):
                mcp.parse_connection(line.replace(token,bad))

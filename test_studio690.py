import json, sqlite3, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import mcp, sessions

class Infrastructure(unittest.TestCase):
    def test_wait_dns_only(self):
        with patch("mcp.time.sleep") as wait, patch("mcp.http_get",side_effect=[
            mcp.BridgeError("dns"),(200,'{"version":"12.18"}'),(200,'{"ok":true}')]):
            mcp.verify_connection("https://example.invalid","secret")
            wait.assert_called_once_with(2)
        with patch("mcp.time.sleep") as wait, patch("mcp.http_get",side_effect=mcp.BridgeError("auth",403)):
            with self.assertRaises(SystemExit):mcp.verify_connection("https://example.invalid","secret")
            wait.assert_not_called()

    def test_cli_match(self):
        with tempfile.TemporaryDirectory() as tmp, patch("mcp.Workspace") as ws, patch("mcp.load_env",return_value=("local","test")),patch("mcp.load_json",return_value={}),patch("work.request",return_value=tmp),patch("exchange.resilient_transfer") as download:
            ws.return_value.blender_code.return_value={"content":[{"text":"DETAIL_POSE=[1,2,3,1,0,0,0,2,1]"}]}
            a,b=[str(Path(tmp)/n) for n in ("before.png","after.png")]
            mcp.run("blender",["closeup",a,"Cube"])
            mcp.run("blender",["closeup",b,"Cube","--match",a])
            self.assertEqual(download.call_count,2)
            self.assertIn("'POSE': [1, 2, 3",ws.return_value.blender_code.call_args.args[0])
            with self.assertRaises(ValueError):mcp.run("blender",["closeup",a,"Cube"])

    def test_empty_frames(self):
        from PIL import Image
        from desktop import critic_frames
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"renders").mkdir()
            rows=[]
            for name,size in [("pixel",1),("flat",100),("detail",100)]:
                path="renders/"+name+".png"
                im=Image.new("RGB",(size,size))
                if name=="detail":im.putpixel((50,50),(1,2,3))
                im.save(root/path)
                rows.append(dict(name=path))
            sheets,good,refs,bad=critic_frames.sheets(root,rows,[])
            self.assertEqual(bad,[r["name"] for r in rows[:2]])
            self.assertEqual(len(good),1)
            self.assertEqual(len(sheets),1)

    def test_task_isolation(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
        create table studio_events(receipt,editor,kind,outcome,filename);
        create table receipts(id,run,status);
        create table runs(id,task);
        insert into runs values(1,'one'),(2,'two');
        insert into receipts values(1,1,'returned'),(2,1,'unknown'),(3,2,'returned');
        insert into studio_events values(1,'unity','snapshot','copy','early.unity'),(2,'unity','edit','',''),(3,'unity','snapshot','copy','other.unity');
        """)
        data=sessions.recovery_summary(db,"one")["unity"]
        self.assertEqual(data["copy"],"early.unity")
        self.assertTrue(data["no_confirmed_copy_since_edit"])
        self.assertEqual(data["last_edit_status"],"unknown")

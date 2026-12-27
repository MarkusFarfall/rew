import tempfile,unittest,sys,os,subprocess
from pathlib import Path
from unittest.mock import Mock
from desktop import services
sys.path.insert(0,str(Path(__file__).parent/"desktop"))
import signal_design

class Portable(unittest.TestCase):
    @unittest.skipUnless(os.name=="nt","PowerShell")
    def test_swap(self):
        for failure, prefix in ((False, ""), (True, ""), (False, "\\\\?\\")):
            with tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp)/"Программа [1]"
                stage=base/".studio-update-test"
                new=stage/"Bridge Studio"
                stale=base/".studio-update-stale"
                stale.mkdir(parents=True)
                (stale/"Workspace").mkdir()
                (stale/"Workspace/projects.sqlite3").write_text("previous")
                for d in (base,new):
                    (d/"binaries").mkdir(parents=True)
                    for name in ("binaries/test","Bridge Studio.exe","README.md"):
                        (d/name).write_text("old" if d==base else "new")
                (base/"Workspace").mkdir()
                (base/"Workspace/db").write_text("user")
                (base/"workspace.path").write_text("D:/External")
                (base/"portable.flag").touch()
                if failure:(new/"README.md").unlink()
                env=dict(os.environ,STUDIO_SWAP_TEST="1",STUDIO_ENGINE="9999991",STUDIO_PARENT="9999992",STUDIO_TARGET=prefix+str(new/"Bridge Studio.exe"),STUDIO_ROOT=prefix+str(base))
                run=subprocess.run(["powershell","-NoProfile","-NonInteractive","-Command",services.SWAP],env=env,capture_output=True,timeout=15)
                self.assertEqual(run.returncode,int(failure),run.stderr[:300])
                self.assertEqual((base/"Workspace/db").read_text(),"user")
                for name in ("binaries/test","Bridge Studio.exe","README.md"):
                    self.assertEqual((base/name).read_text(),"old" if failure else "new")
                self.assertFalse(stage.exists())
                self.assertEqual((base/"update-error.txt").exists(),failure)
                self.assertEqual((base/"workspace.path").read_text(),"D:/External")
                self.assertTrue((base/"portable.flag").exists())
                self.assertEqual((stale/"Workspace/projects.sqlite3").read_text(),"previous")

    def test_sound(self):
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/"signals.json"
            send=Mock(return_value={"content":[{"text":'{"pulses":[[0,500],[120,300]]}'}]})
            d=signal_design.Designer(file,{},lambda:"test",send)
            with self.assertRaises(ValueError):d.handle(dict(prompt="один два три четыре пять шесть семь"))
            with self.assertRaises(ValueError):d.handle(dict(prompt="тук",model="unknown"))
            with self.assertRaises(ValueError):d.handle(dict(remove="builtin"))
            d.worker("мягкий стук","test")
            self.assertEqual(send.call_args.args[1]["model"],"glm-5.3-flash")
            self.assertEqual(d.items,signal_design.Designer(file,{},lambda:"").items)
            self.assertEqual(len(d.items),1)
            for pulses in ([[0,4000]],[[20,440]],[[0,400],[20,440]]):
                with self.assertRaises(ValueError):signal_design.validate(dict(pulses=pulses))


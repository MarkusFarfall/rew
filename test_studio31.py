import hashlib, json, subprocess, tempfile, unittest, zipfile, sys
from pathlib import Path
from unittest.mock import patch
from desktop import services


class Upgrade(unittest.TestCase):
    def test_portable(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)/"original"
            root = home/"Workspace"
            root.mkdir(parents=True)
            (home/"portable.flag").touch()
            (root/"projects.sqlite3").write_bytes(b"untouched")
            pkg = Path(tmp)/"sample.zip"
            with zipfile.ZipFile(pkg,"w") as archive:
                archive.writestr("Bridge Studio/Bridge Studio.exe", b"fixture")
            name="Bridge-Studio-4.0.1-Portable.zip"
            meta=dict(isDraft=False,isPrerelease=False,assets=[dict(name=name,digest="invalid")])
            def release(args,**kw):
                if args[2]=="download":
                    (Path(args[args.index("--dir")+1])/name).write_bytes(pkg.read_bytes())
                return subprocess.CompletedProcess(args,0,json.dumps(meta).encode())
            with patch.object(services,"powershell") as launch,patch.object(services.subprocess,"run",release):
                with self.assertRaises(ValueError):
                    services.upgrade("4.0.1",home,root)
                launch.assert_not_called()
                meta["assets"][0]["digest"]="sha256:"+hashlib.sha256(pkg.read_bytes()).hexdigest()
                target=Path(services.upgrade("4.0.1",home,root))
                launch.assert_called_once()
                self.assertNotEqual(target.parent,home)
                for base in [home,target.parent]:
                    self.assertEqual((base/"Workspace/projects.sqlite3").read_bytes(),b"untouched")


class Skills(unittest.TestCase):
    def test_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile("mcp-agent-v10.0.zip") as z:
                z.extractall(tmp)
                cards=json.loads(z.read("cards.json"))
                self.assertEqual(len(cards),120)
                self.assertEqual(sum(p.endswith("/REFERENCE.md") for p in z.namelist()),120)
            def cli(*args):
                return subprocess.run([sys.executable,"-B","mcp.py",*args],capture_output=True,encoding="utf8",cwd=tmp)
            self.assertEqual(cli("check-skills",*cards).returncode,0)
            for skill,card in cards.items():
                self.assertLessEqual(set(card["requires"]),cards.keys())
            ids=[k for k in cards if k!="unity-hdrp"]
            for phase in ["inspect","build","verify","finish"]:
                output=cli("stage",phase,*ids)
                self.assertEqual(output.returncode,0,output.stderr)
                for k in ids:
                    if cards[k]["phase"]==phase:
                        self.assertIn(cards[k]["tip"],output.stdout)
                if phase=="verify":
                    self.assertEqual(len(set(output.stdout.splitlines())),len(output.stdout.splitlines()))
            self.assertNotEqual(cli("stage","build","unity-urp","unity-hdrp").returncode,0)
            self.assertIn("unity-rendering",cli("stage","build","unity-urp").stdout)

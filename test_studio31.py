import json, subprocess, tempfile, unittest, zipfile, sys

class Skills(unittest.TestCase):
    def test_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile("mcp-agent-v12.28.zip") as z:
                z.extractall(tmp)
                cards=json.loads(z.read("cards.json"))
                self.assertEqual(len(cards),185)
                self.assertEqual(sum(p.endswith("/REFERENCE.md") for p in z.namelist()),185)
            def cli(*args):
                return subprocess.run([sys.executable,"-X","utf8","-B","mcp.py",*args],capture_output=True,encoding="utf8",cwd=tmp)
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

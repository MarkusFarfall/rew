import tempfile
import unittest
from pathlib import Path
import output_policy as policy


class OutputPolicy(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "Workspace"
        self.root.mkdir()

    def test_default_and_relocation(self):
        out = policy.outputs(self.root, "abc")
        self.assertEqual(out["mode"], "auto")
        self.assertEqual(Path(out["project"]), self.root / "Projects/abc")
        policy.save(self.root, "studio")
        target = self.root.rename(self.root.with_name("Moved"))
        self.assertEqual(Path(policy.outputs(target, "abc")["project"]), target / "Projects/abc")

    def test_custom_offline(self):
        folder = self.root.parent / "Мои работы"
        folder.mkdir()
        policy.save(self.root, "custom", str(folder))
        self.assertEqual(Path(policy.outputs(self.root, "test")["project"]), folder / "test")
        folder.rmdir()
        self.assertIsNone(policy.outputs(self.root, "test")["project"])
        self.assertFalse(folder.exists())

    def test_delivery(self):
        target=self.root.parent/"Папка для работы"
        target.mkdir()
        policy.save(self.root,"custom",str(target))
        source=self.root/"exchange"/"exports"/"car.glb"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"v1")
        result=policy.deliver(self.root,"sample","exports/car.glb")
        self.assertEqual(Path(result["path"]),target/"sample/car.glb")
        source.write_bytes(b"v2")
        for bad in ["exports/car.glb","exports/../car.glb","exports/run.cmd"]:
            with self.assertRaises(ValueError): policy.deliver(self.root,"sample",bad)
        self.assertEqual(Path(result["path"]).read_bytes(),b"v1")
        from desktop.agent_alerts import sound
        self.assertFalse(any(sound("quiet",0)[44:]))
        self.assertNotEqual(sound("quiet",50),sound("quiet",100))

    def test_invalid_destinations(self):
        exchange = self.root / "exchange"
        exchange.mkdir()
        with self.assertRaises(ValueError):
            policy.save(self.root, "custom", str(exchange))
        for task in ("..", "a/b", "CON", "C:"):
            with self.assertRaises(ValueError):
                policy.outputs(self.root, task)
        (self.root / policy.PREFS).write_text("bad")
        self.assertIsNone(policy.outputs(self.root, "test")["project"])

from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

import babylon_editor
from desktop.babylon_install import configure
import exchange


class ConnectorTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.project = self.root / "project.bjseditor"
        self.raw = b'{"plugins":[{"nameOrPath":"existing"}],"other":1}'
        self.project.write_bytes(self.raw)

    def test_install_refresh_remove(self):
        configure(self.root, self.project)
        configure(self.root, self.project)
        folder = self.root / "BabylonConnector"
        config = json.loads(self.project.read_bytes())
        self.assertEqual(len(config["plugins"]), 2)
        self.assertTrue(Path(config["plugins"][1]["nameOrPath"]).is_file())
        self.assertEqual(next(folder.glob("*.bak")).read_bytes(), self.raw)
        configure(self.root, self.project, True)
        self.assertEqual(json.loads(self.project.read_bytes()), json.loads(self.raw))

    def test_bad_config(self):
        self.project.write_bytes(b'{"plugins":"unexpected"}')
        with self.assertRaises(ValueError):
            configure(self.root, self.project)
        self.assertEqual(self.project.read_bytes(), b'{"plugins":"unexpected"}')

    def test_discovery_pinned(self):
        folder = self.root / "Bridge Studio/Babylon"
        folder.mkdir(parents=True)
        (folder/"broken.json").write_text("{")
        for i, path in enumerate([self.project, self.root/"other/project.bjseditor"]):
            (folder/f"{i}.json").write_text(json.dumps(dict(project=str(path),pid=23,port=5000+i,token="a"*64)))
        with patch.dict("os.environ", LOCALAPPDATA=str(self.root)):
            self.assertEqual([r["port"] for _,r in babylon_editor.connector_records(self.project)], [5000])

    def test_recursive_files(self):
        exchange.prepare(self.root)
        folder = self.root / "renders/Кадры 1/detail"
        folder.mkdir(parents=True)
        (folder/"new.png").write_bytes(b"PNG")
        (folder/"bad.partial~").touch()
        (self.root/"renders/new.png").touch()
        (self.root/"private").mkdir()
        (self.root/"private/file.png").touch()
        rows = exchange.studio_files(self.root)
        paths = {"/".join(filter(None,[r["group"], r["name"]])) for r in rows}
        self.assertEqual(paths,set(exchange.list_files(self.root)))
        self.assertIn("renders/Кадры 1/detail/new.png",paths)
        self.assertNotIn("private/file.png",paths)
        for name in paths:
            self.assertTrue(exchange.exchange_path(self.root,name).is_file())

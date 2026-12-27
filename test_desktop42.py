from pathlib import Path
import tempfile, sqlite3, json, zipfile, io, unittest, hashlib
from contextlib import closing
from unittest.mock import patch
from desktop import studio_storage as storage, studio_updates as updates


class Local(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.home = self.base / "studio"
        self.root = self.home / "Workspace"
        self.root.mkdir(parents=True)
        self.pointer = self.home / "workspace.path"
        self.dest = self.base / "other"
        self.dest.mkdir()
        (self.root / "asset.png").write_bytes(b"fixture")
        with closing(sqlite3.connect(self.root / "projects.sqlite3")) as db:
            db.execute("create table project(id text)")
            db.execute("insert into project values ('test')")
            db.commit()

    def test_move(self):
        target = Path(storage.relocate(self.root, self.dest, self.pointer))
        self.assertEqual(self.pointer.read_text("utf8"), str(target))
        self.assertTrue((self.root / "asset.png").exists())
        self.assertEqual((target / "asset.png").read_bytes(), b"fixture")
        with closing(sqlite3.connect(target / "projects.sqlite3")) as db:
            self.assertEqual(db.execute("select * from project").fetchone()[0], "test")
        with self.assertRaises(ValueError):
            storage.relocate(self.root, self.dest, self.pointer)

    def test_failure_leaves_pointer(self):
        with self.assertRaises(ValueError):
            storage.plan(self.root, self.root)
        with patch.object(storage, "checksum", side_effect=[b"1", b"2"]):
            with self.assertRaises(ValueError):
                storage.relocate(self.root, self.dest, self.pointer)
        self.assertFalse(self.pointer.exists())
        self.assertFalse(list(self.dest.iterdir()))

    def release(self, portable, invalid=False):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr("Bridge Studio/Bridge Studio.exe", b"fixture")
            archive.writestr("Bridge Studio/portable.flag", "1")
            if invalid:
                archive.writestr("../outside", b"bad")
        body = data.getvalue()
        if portable:
            (self.home / "portable.flag").touch()
        name = "Bridge-Studio-5.10.0-" + ("Portable.zip" if portable else "Setup.exe")
        return body, dict(
            tag_name="studio-v5.10.0",
            draft=False,
            prerelease=False,
            assets=[
                dict(
                    name=name,
                    state="uploaded",
                    digest="sha256:" + hashlib.sha256(body).hexdigest(),
                    size=len(body),
                )
            ],
        )

    def stage(self, portable, invalid=False):
        body, meta = self.release(portable, invalid)
        server = updates.Updates(self.home, self.root)
        with patch.object(
            updates,
            "fetch",
            side_effect=[io.BytesIO(json.dumps(meta).encode()), io.BytesIO(body)],
        ):
            server.worker("check", {})
            self.assertEqual(server.status()["state"], "available")
            server.worker("download", server.status())
            self.assertEqual(server.status()["state"], "ready")
        return server

    def test_installer(self):
        server = self.stage(False)
        path = server.install()
        self.assertEqual(path.suffix, ".exe")
        self.assertEqual(
            (path.parent / "Workspace-backup/asset.png").read_bytes(), b"fixture"
        )

    def test_portable(self):
        server = self.stage(True)
        path = server.install()
        self.assertEqual((self.root / "asset.png").read_bytes(), b"fixture")
        self.assertFalse((path.parent/"Workspace").exists())

    def test_portable_restart_reuses_verified_package(self):
        original = self.stage(True)
        self.assertFalse(list(self.home.glob(".studio-update-*")))
        again = updates.Updates(self.home,self.root)
        with patch.object(updates,"fetch") as fetch:
            again.worker("download",original.status())
            fetch.assert_not_called()
        self.assertEqual(again.status()["state"], "ready")
        self.assertEqual(original.package,again.package)
        target = again.install()
        self.assertTrue(target.is_file())
        self.assertFalse(original.package.exists())
        self.assertEqual(len(list(self.home.glob(".studio-update-*"))),1)

    def test_failed_portable_extraction_leaves_no_stage(self):
        server=self.stage(True,True)
        with self.assertRaises(ValueError):
            server.install()
        self.assertFalse(list(self.home.glob(".studio-update-*")))
        self.assertEqual((self.root / "asset.png").read_bytes(), b"fixture")

    def test_changed_download(self):
        server = self.stage(False)
        server.package.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            server.install()

    def test_invalid_archive(self):
        server = self.stage(True, True)
        with self.assertRaises(ValueError):
            server.install()

    def test_release_checks(self):
        body, meta = self.release(False)
        for override in [
            dict(draft=True),
            dict(prerelease=True),
            dict(tag_name="studio-v3.0.0"),
            dict(assets=[]),
        ]:
            server = updates.Updates(self.home, self.root)
            with patch.object(
                updates,
                "fetch",
                return_value=io.BytesIO(json.dumps({**meta, **override}).encode()),
            ):
                server.worker("check", {})
            self.assertIn(server.status()["state"], ("error", "current"))

    def test_api_unreachable(self):
        _, meta = self.release(True)
        with patch.object(updates,"fetch",side_effect=[TimeoutError(),io.BytesIO(json.dumps(meta).encode())]) as fetch:
            self.assertEqual(updates.latest(True)["version"], "5.10.0")
            self.assertEqual(fetch.call_args.args[0],updates.MANIFEST)

    def test_drop_mid_download(self):
        body,meta=self.release(True)
        server=updates.Updates(self.home,self.root)
        with patch.object(updates,"fetch",side_effect=[io.BytesIO(json.dumps(meta).encode()),io.BytesIO(body[:50]),io.BytesIO(body)]), patch.object(updates.time,"sleep"):
            server.worker("check",{})
            server.worker("download",server.status())
            self.assertEqual(server.status()["state"],"ready")
            self.assertEqual(server.package.read_bytes(),body)

    def test_network_error_and_no_permissions(self):
        _,meta=self.release(True)
        server=updates.Updates(self.home,self.root)
        with patch.object(updates,"fetch",side_effect=TimeoutError()):
            server.worker("check",{})
        self.assertIn("время ожидания",server.status()["error"])
        with patch.object(updates,"fetch",return_value=io.BytesIO(json.dumps(meta).encode())):
            server.worker("check",{})
        with patch.object(updates.tempfile,"mkdtemp",side_effect=PermissionError()):
            server.worker("download",server.status())
        self.assertIn("нет прав",server.status()["error"])

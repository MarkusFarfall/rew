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
        name = "Bridge-Studio-9.9.9-" + ("Portable.zip" if portable else "Setup.exe")
        return body, dict(
            tag_name="studio-v9.9.9",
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
        self.assertEqual(path, self.home / "StudioCache/setup-update.exe")
        self.assertEqual((self.root / "asset.png").read_bytes(), b"fixture")
        self.assertFalse(list(self.base.rglob("Workspace-backup")))
        self.assertFalse(list(self.base.rglob("Studio-*")))
        again = updates.Updates(self.home, self.dest)
        with patch.object(updates,"fetch") as fetch:
            again.worker("download",server.status())
            fetch.assert_not_called()
        self.assertEqual(again.install(),path)
        self.assertEqual(again.status()["workspace"],str(self.dest))
        from desktop import services
        with patch.object(services,"powershell") as ps:
            services.launch_update(path,self.home,portable=False,digest=again.status()["digest"])
            self.assertEqual(ps.call_args.kwargs["STUDIO_ROOT"],str(self.home))
            self.assertIn("/D='+$homeDir",ps.call_args.args[0])
            with self.assertRaises(ValueError):
                services.launch_update(path,self.dest,portable=False,digest=again.status()["digest"])

    def test_setup_nsis_destination(self):
        import os, subprocess
        from desktop import services
        compiler = Path(os.environ.get("LOCALAPPDATA","")) / "tauri/NSIS-3.13/makensis.exe"
        if os.name != "nt" or not compiler.is_file():
            self.skipTest("Requires Windows and Tauri NSIS 3.13")
        # Compile a probe that records the final install directory without installing anything.
        home=self.base/"Диск [ Программы ]"/"Bridge Studio"
        cache=home/"StudioCache"
        cache.mkdir(parents=True)
        target=cache/"setup-update.exe"
        script=cache/"probe.nsi"
        script.write_text(r'''Unicode true
Name "Path probe"
OutFile "setup-update.exe"
RequestExecutionLevel user
SilentInstall silent
InstallDir "$TEMP\fallback"
Section
FileOpen $0 "$EXEDIR\destination.txt" w
FileWriteUTF16LE $0 "$INSTDIR"
FileClose $0
SectionEnd
''',encoding="utf8")
        subprocess.run([compiler,"/V1",script],cwd=cache,check=True)
        subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',services.SETUP],env=dict(os.environ,STUDIO_PARENT="2147483646",STUDIO_ENGINE="2147483645",STUDIO_TARGET=str(target),STUDIO_ROOT=str(home),STUDIO_HASH=hashlib.sha256(target.read_bytes()).hexdigest()),creationflags=subprocess.CREATE_NO_WINDOW,timeout=15,check=True)
        dest=(cache/'destination.txt').read_text("utf-16-le")
        self.assertEqual(dest, str(home))

    def test_mixed_install(self):
        (self.home/"portable.flag").touch()
        (self.home/"uninstall.exe").touch()
        self.assertFalse(updates.Updates(self.home,self.root,"bridge-studio.exe").portable)
        self.assertTrue(updates.Updates(self.home,self.root,"Bridge Studio.exe").portable)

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
            self.assertEqual(updates.latest(True)["version"], "9.9.9")
            self.assertEqual(fetch.call_args.args[0],updates.MANIFEST)

    def test_tls_uses_windows_for_manifest_and_binary(self):
        body,meta=self.release(True)
        server=updates.Updates(self.home,self.root)
        err=updates.urllib.error.URLError(updates.ssl.SSLError("fixture"))
        with patch.object(updates.os,"name","nt"), patch.object(updates.urllib.request,"urlopen",side_effect=err), patch.object(
            updates,"WindowsDownload",side_effect=[io.BytesIO(json.dumps(meta).encode()),io.BytesIO(body)]
        ) as native:
            server.worker("check",{})
            server.worker("download",server.status())
            self.assertEqual(native.call_count,2)
            self.assertEqual(server.status()["state"],"ready")
            self.assertEqual(server.package.read_bytes(),body)

    def test_tls_both_transports_fail_closed(self):
        err=OSError("private details")
        err.winerror=12175
        with patch.object(updates.os,"name","nt"), patch.object(updates.urllib.request,"urlopen",side_effect=updates.ssl.SSLError("secret")), patch.object(
            updates,"WindowsDownload",side_effect=err
        ), self.assertRaises(ValueError) as caught:
            updates.latest(True)
        self.assertIn("12175",str(caught.exception))
        self.assertNotIn("private",str(caught.exception))
        self.assertNotIn("secret",str(caught.exception))

    def test_tls_mid_stream(self):
        class Broken(io.BytesIO):
            def read(self,n):
                if self.tell():raise updates.ssl.SSLError("broken")
                return super().read(5)
        body,meta=self.release(True)
        server=updates.Updates(self.home,self.root)
        with patch.object(updates.os,"name","nt"), patch.object(updates,"fetch",side_effect=[
            io.BytesIO(json.dumps(meta).encode()),Broken(body)
        ]),patch.object(updates,"WindowsDownload",return_value=io.BytesIO(body)),patch.object(updates.time,"sleep"):
            server.worker("check",{})
            server.worker("download",server.status())
            self.assertEqual(server.status()["state"],"ready")
            self.assertEqual(server.package.read_bytes(),body)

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

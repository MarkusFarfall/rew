from pathlib import Path
import tempfile,hashlib,subprocess,zipfile
import unittest
import unity_delivery as d
class Backup(unittest.TestCase):
    @unittest.skipUnless(Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe").exists(),"Windows .NET Framework")
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            assets=root/'Assets'
            assets.mkdir()
            f=assets/'Test.cs'
            f.write_bytes(b'old')
            meta=assets/'Test.cs.meta'
            meta.write_bytes(b'GUID')
            z=root/'source.zip'
            with zipfile.ZipFile(z,'w') as archive:archive.writestr('Test.cs',b'new')
            sha=lambda b:hashlib.sha256(b).hexdigest()
            header="""using System;
        namespace UnityEditor { static class EditorApplication {public static bool isPlayingOrWillChangePlaymode=false,isCompiling=false,isUpdating=false;}
        static class AssetDatabase {public static void Refresh(){}}}
        namespace UnityEngine {static class Application {public static string dataPath=System.IO.Path.Combine(Environment.CurrentDirectory,"Assets");}
        static class Debug {public static void Log(string s){Console.WriteLine(s);}}}
        class App{static void Main(string[] args){Console.WriteLine(args.Length==0?Push():Restore(args));}
        static string Push(){"""
            src=header+'var names=new[]{"Assets/Test.cs"};var before=new[]{"'+sha(b'old')+'"};var zipPath="source.zip";var expected="'+sha(z.read_bytes())+'";'+d.PUSH+'}static string Restore(string[] arg){'+d.RESTORE+'}}'
            (root/'program.cs').write_text(src)
            subprocess.run([r'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe','/nologo','/r:System.IO.Compression.dll','program.cs'],cwd=root,check=True)
            exe=str(root/'program.exe')
            subprocess.run([exe],cwd=root,check=True)
            saved=next((root/'StudioBackups').iterdir())
            assert (saved/'Assets/Test.cs.meta').read_bytes()==b'GUID'
            assert f.read_bytes()==b'new'
            args=[exe,saved.name,'Assets/Test.cs',sha(b'new'),sha(b'old')]
            subprocess.run(args,cwd=root,check=True)
            assert f.read_bytes()==b'old'
            print('C# backup + SHA guarded restore OK')


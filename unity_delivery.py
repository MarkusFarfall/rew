"""Small Unity snippets with out-of-band source transfer and explicit scene guards."""
from pathlib import Path
import json
import re
import tempfile
import zipfile
import exchange
import workflow


def check_asset(target):
    if not re.fullmatch(r"Assets/(?:[\w-][\w .-]*[\w-]/|[\w-]/)*[\w-][\w.-]*\.(cs|shader|hlsl|compute|py)",target) or len(target)>220:
        raise ValueError("Use source paths under Assets/")

def manifest(entries):
    if not isinstance(entries, list) or not 1 <= len(entries) <= 24:
        raise ValueError("Expected 1–24 manifest rows")
    seen = set()
    for row in entries:
        target = row["asset"]
        check_asset(target)
        if target.casefold() in seen or not re.fullmatch("new|[a-f0-9]{64}",row["before"]):
            raise ValueError("Use unique destinations and before=new or the current SHA-256")
        local = Path(row["local"])
        if local.name != target.split("/")[-1] or local.stat().st_size>4*1024**2:
            raise ValueError("Match local and target filenames, max 4 MiB each")
        seen.add(target.casefold())


SCENE = """
var s=UnityEngine.SceneManagement.SceneManager.GetActiveScene();
return UnityEngine.Application.dataPath+"|"+s.path+"|"+s.isDirty;
"""


def run(ws,args,folder,upload,unpack,failed):
    def execute(code):
        value=unpack(ws.call("unity.execute_code",dict(action="execute",code=code)),failed)
        if not isinstance(value,dict) or not isinstance(value.get("result"),str):
            raise ValueError("Unity returned no result. Verify files and compilation before retrying.")
        return value["result"]

    if args[0]=="guard":
        assets,active,dirty=execute(SCENE).split("|")
        print(json.dumps(dict(assets=assets,active=active or "Untitled",dirty=dirty),ensure_ascii=False))
        if not active or active!=args[1]:
            raise ValueError("Scene mismatch after restart. Check unsaved work before opening the intended scene. Do not replay edits.")
        return
    if args[0]=="restore":
        row=json.loads(Path(args[1].removeprefix("@")).read_text("utf-8-sig"))
        if not isinstance(row,dict) or not re.fullmatch("[a-f0-9]{32}",str(row.get("backup"))) or not re.fullmatch("[a-f0-9]{64}",str(row.get("before"))) or not re.fullmatch("[a-f0-9]{64}",str(row.get("original"))):
            raise ValueError("Expected backup ID, current before hash and original SHA-256")
        target=row.get("asset","")
        check_asset(target)
        print(execute("var arg=new string[]{"+",".join(json.dumps(row[k]) for k in ("backup","asset","before","original"))+"};"+RESTORE))
        return
    rows=json.loads(Path(args[1].removeprefix("@")).read_text("utf-8-sig"))
    manifest(rows)
    with tempfile.TemporaryDirectory() as tmp:
        archive=Path(tmp)/"source.zip"
        workflow.archive(archive,[r["local"] for r in rows])
        digest=exchange.digest(archive)
        uploaded=upload(archive)
        if not isinstance(uploaded,str) or not uploaded.replace(chr(92),"/").endswith("/"+digest+".zip"):
            raise ValueError("Bridge did not confirm the uploaded archive path. No Unity writes attempted.")
        remote=uploaded.replace(chr(92),"/")
    def array(key):
        return "new string[]{"+",".join(json.dumps(r[key]) for r in rows)+"}"
    code=("var names="+array("asset")+";var before="+array("before")+";var zipPath="+
          json.dumps(remote)+";var expected="+json.dumps(digest)+";"+PUSH)
    print("Applying once. If disconnected verify all destinations before continuing.",flush=True)
    print(execute(code))


PUSH = r"""
if(UnityEditor.EditorApplication.isPlayingOrWillChangePlaymode || UnityEditor.EditorApplication.isCompiling || UnityEditor.EditorApplication.isUpdating)
    throw new System.Exception("Stop Play and wait for compilation first");
var root=System.IO.Path.GetDirectoryName(UnityEngine.Application.dataPath);
var targets=new System.Collections.Generic.List<string>();
using(var sha=System.Security.Cryptography.SHA256.Create()){
    System.Func<System.IO.Stream,string> hash=stream=>System.BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
    using(var file=System.IO.File.OpenRead(zipPath)){
        if(hash(file)!=expected)throw new System.Exception("Archive changed");
        file.Position=0;
        using(var z=new System.IO.Compression.ZipArchive(file,System.IO.Compression.ZipArchiveMode.Read)){
            for(int i=0;i<names.Length;i++){
                var path=root;
                foreach(var part in names[i].Split('/')){
                    path=System.IO.Path.Combine(path,part);
                    if((System.IO.Directory.Exists(path)||System.IO.File.Exists(path)) &&
                       (System.IO.File.GetAttributes(path)&System.IO.FileAttributes.ReparsePoint)!=0)
                        throw new System.Exception("Linked path");
                }
                string old="new";
                if(System.IO.File.Exists(path))using(var input=System.IO.File.OpenRead(path))old=hash(input);
                if(old!=before[i] || !System.IO.Directory.Exists(System.IO.Path.GetDirectoryName(path)) ||
                   z.GetEntry(System.IO.Path.GetFileName(path))==null)
                    throw new System.Exception("Check directory or before hash: "+names[i]+" current="+old);
                targets.Add(path);
            }
            var backup=System.Guid.NewGuid().ToString("N");
            var baseDir=System.IO.Path.Combine(root,"StudioBackups");
            if(System.IO.Directory.Exists(baseDir) && (System.IO.File.GetAttributes(baseDir)&System.IO.FileAttributes.ReparsePoint)!=0)throw new System.Exception("Linked backup path");
            var dir=System.IO.Path.Combine(baseDir,backup);
            long needed=file.Length+16777216;
            foreach(var e in z.Entries) needed+=e.Length;
            foreach(var t in targets)if(System.IO.File.Exists(t))needed+=new System.IO.FileInfo(t).Length;
            if(new System.IO.DriveInfo(System.IO.Path.GetPathRoot(root)).AvailableFreeSpace<needed)throw new System.Exception("Insufficient space");
            for(int i=0;i<targets.Count;i++)if(before[i]!="new"){
                var saved=System.IO.Path.Combine(dir,names[i]);
                System.IO.Directory.CreateDirectory(System.IO.Path.GetDirectoryName(saved));
                System.IO.File.Copy(targets[i],saved);
                if(System.IO.File.Exists(targets[i]+".meta"))System.IO.File.Copy(targets[i]+".meta",saved+".meta");
            }
            if(System.IO.Directory.Exists(dir))UnityEngine.Debug.Log("Studio backup "+dir);
            for(int i=0;i<targets.Count;i++){
                var path=targets[i];
                var tmp=path+"."+System.Guid.NewGuid().ToString("N")+"~";
                try{
                    using(var input=z.GetEntry(System.IO.Path.GetFileName(path)).Open())
                    using(var output=new System.IO.FileStream(tmp,System.IO.FileMode.CreateNew))input.CopyTo(output);
                    if(before[i]=="new")System.IO.File.Move(tmp,path);
                    else {
                        using(var f=System.IO.File.OpenRead(path))if(hash(f)!=before[i])throw new System.Exception("Changed during upload");
                        System.IO.File.Replace(tmp,path,null);
                    }
                } finally {if(System.IO.File.Exists(tmp))System.IO.File.Delete(tmp);}
            }
            if(System.IO.Directory.Exists(dir))targets.Add("Backup "+dir);
        }
    }
}
UnityEditor.AssetDatabase.Refresh();
return string.Join("\n",targets.ToArray());
"""


RESTORE = r"""
if(UnityEditor.EditorApplication.isPlayingOrWillChangePlaymode || UnityEditor.EditorApplication.isCompiling || UnityEditor.EditorApplication.isUpdating)
    throw new System.Exception("Stop Play and wait for compilation first");
var root=System.IO.Path.GetDirectoryName(UnityEngine.Application.dataPath);
var dst=System.IO.Path.Combine(root,arg[1]);
var src=System.IO.Path.Combine(root,"StudioBackups",arg[0],arg[1]);
foreach(var name in new[]{src,dst}){
    for(var p=name;p!=root;p=System.IO.Path.GetDirectoryName(p))
        if((System.IO.File.GetAttributes(p)&System.IO.FileAttributes.ReparsePoint)!=0)throw new System.Exception("Linked path");
}
using(var sha=System.Security.Cryptography.SHA256.Create()){
    System.Func<string,string> hash=p=>System.BitConverter.ToString(sha.ComputeHash(System.IO.File.ReadAllBytes(p))).Replace("-","").ToLowerInvariant();
    if(hash(src)!=arg[3] || hash(dst)!=arg[2])throw new System.Exception("Changed file or backup");
    var tmp=dst+"."+System.Guid.NewGuid().ToString("N")+"~";
    try {
        System.IO.File.Copy(src,tmp);
        if(hash(tmp)!=arg[3] || hash(dst)!=arg[2])throw new System.Exception("File changed");
        System.IO.File.Replace(tmp,dst,null);
    }finally{if(System.IO.File.Exists(tmp))System.IO.File.Delete(tmp);}
}
UnityEditor.AssetDatabase.Refresh();
return dst;
"""

"""Read active scene objects and render an indexed page with a temporary camera."""

import json
from pathlib import Path
import math
import secrets


def script(query, prefix):
    if not isinstance(query, dict) or set(query) - {
        "match",
        "component",
        "offset",
        "limit",
        "yaw",
        "ids",
        "root",
    }:
        raise ValueError("Expected match, component, root, ids, yaw, limit or offset")
    offset = query.get("offset", 0)
    limit = query.get("limit", 12)
    yaw = query.get("yaw", 30)
    ids = query.get("ids", [])
    if not (
        type(limit) == type(offset) == int
        and 1 <= limit <= 12
        and 0 <= offset <= 100000
        and isinstance(yaw, (int, float))
        and math.isfinite(yaw)
        and abs(yaw) <= 360
        and isinstance(ids, list)
        and len(ids) <= 12
        and all(type(n) == int and -(2**31) < n < 2**31 for n in ids)
    ):
        raise ValueError(
            "Use up to 12 integer IDs, offset >=0, limit 1–12, yaw -360..360"
        )

    def string(k):
        x = query.get(k, "")
        if not isinstance(x, str) or len(x) > 256:
            raise ValueError("Invalid selector")
        return json.dumps(x)

    return (
        "var filter="
        + string("match")
        + ";var component="
        + string("component")
        + ";var rootName="
        + string("root")
        + ";"
        + "var ids=new int[]{"
        + ",".join(map(str, ids))
        + "};"
        + f"int skip={offset},limit={limit};float yaw={float(yaw)}f;"
        + "string prefix="
        + json.dumps(prefix)
        + ";"
        + CS
    )


def capture(ws, dest, query, folder, review, unpack, failed):
    dest = Path(dest)
    index = dest.with_suffix(".json")
    if (
        dest.suffix.lower() not in (".jpg", ".jpeg")
        or dest.exists()
        or index.exists()
        or not dest.parent.is_dir()
    ):
        raise ValueError("Choose a fresh .jpg name for the sheet and its .json index")
    prefix = "renders/items-" + secrets.token_hex(8) + "-"
    code = script(query, folder().replace("\\", "/") + "/" + prefix)
    result = unpack(
        ws.call("unity.execute_code", dict(action="execute", code=code)), failed
    )
    rows = result["result"].splitlines()
    total = int(rows[0])
    items = []
    for row in rows[1:]:
        ident, occluded, path = row.split("\t", 2)
        items.append(
            dict(
                index=len(items) + 1,
                id=int(ident),
                path=path,
                possible_obstruction=occluded == "1",
                frame=prefix + str(len(items)) + ".jpg",
            )
        )
    report = dict(
        total=total, offset=query.get("offset", 0), items=items, selector=query
    )
    with index.open("x", encoding="utf8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False), flush=True)
    if items:
        review(str(dest), [i["frame"] for i in items])


CS = r"""
var scene=UnityEngine.SceneManagement.SceneManager.GetActiveScene();
var entries=new System.Collections.Generic.List<UnityEngine.Transform>();
var labels=new System.Collections.Generic.List<string>();
var boxes=new System.Collections.Generic.List<UnityEngine.Bounds>();
// Some Unity compilers reject direct calls to the obsolete integer ID API.
var getId=typeof(UnityEngine.Object).GetMethod("GetInstanceID",System.Type.EmptyTypes);
if(getId==null)throw new System.NotSupportedException("Integer IDs unavailable in this Unity version");
int count=0;
foreach(var root in scene.GetRootGameObjects()) {
    if(rootName!="" && root.name!=rootName)continue;
    foreach(var tr in root.GetComponentsInChildren<UnityEngine.Transform>(false)){
        if(!tr.gameObject.activeInHierarchy)continue;
        if(ids.Length>0 && System.Array.IndexOf(ids,(int)getId.Invoke(tr.gameObject,null))<0)continue;
        if(filter!="" && tr.name.IndexOf(filter,System.StringComparison.OrdinalIgnoreCase)<0)continue;
        if(component!="" && tr.GetComponent(component)==null)continue;
        if(component=="" && filter=="" && ids.Length==0 && !tr.GetComponent<UnityEngine.Renderer>())continue;
        var box=new UnityEngine.Bounds();
        bool found=false;
        foreach(var r in tr.GetComponentsInChildren<UnityEngine.Renderer>(false)){
            if(!r.enabled || !(r is UnityEngine.MeshRenderer || r is UnityEngine.SkinnedMeshRenderer || r is UnityEngine.SpriteRenderer))continue;
            if(found)box.Encapsulate(r.bounds);else box=r.bounds;
            found=true;
        }
        if(!found || !(box.extents.magnitude>0.0001f && box.extents.magnitude<100000f))continue;
        if(count++<skip || entries.Count>=limit)continue;
        var label=tr.name;
        for(var p=tr.parent;p!=null;p=p.parent)label=p.name+"/"+label;
        labels.Add(label.Replace('\n',' ').Replace('\r',' ').Replace('\t',' '));
        entries.Add(tr);boxes.Add(box);
    }
}
var output=new System.Text.StringBuilder(count.ToString());
if(entries.Count==0)return output.ToString();
var go=new UnityEngine.GameObject("__StudioReview");
go.hideFlags=UnityEngine.HideFlags.HideAndDontSave;
var old=UnityEngine.RenderTexture.active;
UnityEngine.RenderTexture target=null;
UnityEngine.Texture2D pixels=null;
try{
    var cam=go.AddComponent<UnityEngine.Camera>();
    cam.enabled=false;
    cam.fieldOfView=42;
    cam.aspect=1;
    cam.clearFlags=UnityEngine.CameraClearFlags.SolidColor;
    cam.backgroundColor=new UnityEngine.Color(0.16f,0.17f,0.19f);
    target=UnityEngine.RenderTexture.GetTemporary(640,640,24);
    cam.targetTexture=target;
    pixels=new UnityEngine.Texture2D(640,640,UnityEngine.TextureFormat.RGB24,false);
    for(int i=0;i<entries.Count;i++){
        var tr=entries[i];
        var b=boxes[i];
        float radius=b.extents.magnitude;
        float dist=radius*3.1f;
        var dir=UnityEngine.Quaternion.Euler(16,yaw,0)*UnityEngine.Vector3.forward;
        go.transform.position=b.center-dir*dist;
        go.transform.LookAt(b.center);
        cam.nearClipPlane=UnityEngine.Mathf.Max(0.0001f,dist-radius*1.1f);
        cam.farClipPlane=dist+radius*3f;
        UnityEngine.RaycastHit hit;
        bool blocked=UnityEngine.Physics.Raycast(go.transform.position,dir,out hit,dist) && !hit.transform.IsChildOf(tr);
        cam.Render();
        UnityEngine.RenderTexture.active=target;
        pixels.ReadPixels(new UnityEngine.Rect(0,0,640,640),0,0);
        pixels.Apply();
        var bytes=UnityEngine.ImageConversion.EncodeToJPG(pixels,90);
        using(var stream=new System.IO.FileStream(prefix+i+".jpg",System.IO.FileMode.CreateNew))stream.Write(bytes,0,bytes.Length);
        output.Append("\n"+(int)getId.Invoke(tr.gameObject,null)+"\t"+(blocked?"1":"0")+"\t"+labels[i]);
    }
    cam.targetTexture=null;
}finally{
    UnityEngine.RenderTexture.active=old;
    UnityEngine.Object.DestroyImmediate(go);
    if(pixels!=null)UnityEngine.Object.DestroyImmediate(pixels);
    if(target!=null)UnityEngine.RenderTexture.ReleaseTemporary(target);
}
return output.ToString();
"""

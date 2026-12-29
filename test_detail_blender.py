"""Run with blender -b --factory-startup --python-exit-code 2 --python test_detail_blender.py."""
if __name__=="__main__":
    import bpy,sys,tempfile,shutil,io,contextlib,time,os
    from pathlib import Path
    sys.path.insert(0,str(Path(__file__).parent))
    import detail_view,safety
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp).resolve()
        bpy.ops.wm.save_as_mainfile(filepath=str(root/"model.blend"))
        def execute(code):
            output=io.StringIO()
            with contextlib.redirect_stdout(output):exec(code,{})
            return output.getvalue()
        def snap(file,extra):
            detail_view.capture([str(root/file),"Cube"]+extra,str(root),file,execute,lambda a,b:shutil.copyfile(root/a,b),"task")
        before=(len(bpy.data.scenes),len(bpy.data.objects),len(bpy.data.cameras),bpy.context.scene.camera)
        snap("a.png",[])
        bpy.data.objects["Cube"].scale.x=.5
        snap("b.png",["--match",str(root/"a.png"),"--xray"])
        assert before==(len(bpy.data.scenes),len(bpy.data.objects),len(bpy.data.cameras),bpy.context.scene.camera)
        assert (root/"a.png").read_bytes()!=(root/"b.png").read_bytes()
        folder=root/"StudioRecovery"
        folder.mkdir()
        for i in range(12):
            p=folder/f"auto-after-{i:016x}.blend"
            p.write_bytes(b"fixture")
            os.utime(p,(1000000000+i,1000000000+i))
        (folder/"auto-custom.blend").write_bytes(b"mine")
        result=execute(safety.program("blender",dict(task="test",project=str(root)),False))
        assert "STUDIO_RECOVERY copy" in result,result
        assert len(list(folder.glob("auto-after-*.blend")))==12 and (folder/"auto-custom.blend").exists()
        assert (folder/"auto-after-0000000000000000.blend").exists()
        assert bpy.data.filepath==str(root/"model.blend")
        print("Rotation and camera OK")

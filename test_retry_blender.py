"""Run via background Blender with factory settings, no user file."""
if __name__=="__main__":
    import bpy,tempfile,sys,json,time
    from pathlib import Path
    sys.path.insert(0,str(Path(__file__).parent))
    import render_jobs as jobs
    def wait(path):
        for _ in range(300):
            data=json.loads(path.read_text())
            if data["state"] in ("done","error"):return data
            time.sleep(.2)
        raise TimeoutError()
    with tempfile.TemporaryDirectory() as temp:
        base=Path(temp).resolve()
        root=base/"renders"
        root.mkdir()
        (base/"exports").mkdir()
        label="job-0123456789abcdef"
        s=bpy.context.scene
        s.render.resolution_x=s.render.resolution_y=128
        s.render.engine="CYCLES"
        s.cycles.samples=1
        s.cycles.use_denoising=False
        cam=s.camera.copy()
        s.collection.objects.link(cam)
        jobs.WORKER=jobs.WORKER.replace("        result=bpy.ops.render.render", "        if n==2:raise RuntimeError('Out of memory')\n        result=bpy.ops.render.render")
        exec(jobs.command(str(base),label,[s.camera.name,cam.name],True),{})
        manifest=root/(label+".json")
        initial=wait(manifest)
        assert initial["state"]=="error" and len(initial["files"])==1,initial
        first=base/initial["files"][0]
        before=first.stat().st_mtime_ns
        import importlib
        importlib.reload(jobs)
        exec(jobs.retry_command(str(base),label),{})
        result=wait(manifest)
        assert result["state"]=="done" and len(result["files"])==2,result
        assert first.stat().st_mtime_ns==before
        try:exec(jobs.retry_command(str(base),label),{})
        except ValueError:pass
        else:raise AssertionError("Repeated resume")
        print("First frame preserved, second completed, duplicate blocked")
        time.sleep(2)

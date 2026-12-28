import unittest
from types import SimpleNamespace as Obj
from unittest.mock import patch
import sys
import render_jobs


class Preview(unittest.TestCase):
    def test_batch_requires_intent(self):
        self.assertEqual(render_jobs.quality_mode(["left","right"]), "preview")
        with self.assertRaises(ValueError):
            render_jobs.quality_mode(["a","b","c"])
        for flag, quality in [("--overview","preview"),("--final","final")]:
            cameras=["a",flag,"b","c"]
            self.assertEqual(render_jobs.quality_mode(cameras),quality)
            self.assertEqual(cameras,["a","b","c"])
        with self.assertRaises(ValueError):
            render_jobs.quality_mode(["--overview","--final"])

    def worker_settings(self,quality,x=3840,y=2160,percent=100,samples=512):
        render=Obj(resolution_x=x,resolution_y=y,resolution_percentage=percent,use_compositing=True)
        scene=Obj(render=render,cycles=Obj(samples=samples,max_bounces=12),view_layers=[Obj(samples=64)])
        job={"scene":"test","quality":quality}
        # Execute through sizing only, without a GPU, files or actual render.
        source=render_jobs.WORKER.split("    scene.render.image_settings.file_format")[0]+"except Exception: raise"
        with patch.dict(sys.modules,bpy=Obj(data=Obj(scenes={"test":scene}))):
            exec(source,dict(folder=".",job=job))
        return scene,job["resolution"]

    def test_preview(self):
        scene,size=self.worker_settings("preview",2160,3840)
        self.assertEqual(size,[540,960])
        self.assertEqual(scene.cycles.samples,12)
        self.assertEqual(scene.view_layers[0].samples,12)
        self.assertFalse(scene.render.use_compositing)
        scene,size=self.worker_settings("preview",800,600,50,4)
        self.assertEqual(size,[400,300])
        self.assertEqual(scene.cycles.samples,4)

    def test_delivery(self):
        scene,size=self.worker_settings("final")
        self.assertEqual(size,[3840,2160])
        self.assertEqual(scene.cycles.samples,512)
        self.assertTrue(scene.render.use_compositing)

"""Synthetic perspective with independent reprojection through Blender camera axes."""
import contextlib
import io
import itertools
import json
import unittest
from unittest.mock import patch

import camera_fit
import mcp
import render_jobs


def fixture(scale=1):
    points={}
    for i,(x,y,z) in enumerate(itertools.product((-1,1), repeat=3)):
        # A tilted camera looking down local -Z.
        u=375+820*(.8*x+.6*z+.2)/(6+.6*x-.8*z)
        v=500-820*(y-.3)/(6+.6*x-.8*z)
        points[str(i)]=[[scale*x,scale*y,scale*z],[u,v]]
    return dict(points=points,size=[750,1000],check={"center":[[0,0,0],[400,541]]})


class CameraTest(unittest.TestCase):
    def test_reproject_in_blender_convention(self):
        import numpy as np
        for scale in (.001,1,50):
            spec=fixture(scale)
            report=camera_fit.fit(spec)
            self.assertFalse(report["warnings"])
            self.assertEqual(report["rms_px"],0)
            self.assertAlmostEqual(report["focal_px"],820,places=2)
            pose=report["camera"]
            inverse=np.linalg.inv(pose["matrix"])
            for xyz,uv in spec["points"].values():
                x,y,z,_=inverse @ [*xyz,1]
                self.assertLess(z,0)
                f=750*pose["lens_mm"]/36
                np.testing.assert_allclose([375-f*x/z,500+f*y/z],uv,atol=.001)

    def test_only_requested_likeness(self):
        import sessions
        for task in ["Часы как на фото","Точная копия Casio","Match the reference","Модель 1в1"]:
            self.assertIn("review camera",sessions.self_check(dict(task=task)))
        for task in ["Стол из дерева","Игра 1в1","Референс только для вдохновения","Не копируй как на фото","square aspect ratio 1:1"]:
            self.assertNotIn("review camera",sessions.self_check(dict(task=task)))

    def test_holdout_never_moves_fit(self):
        spec=fixture()
        spec["focal_px"]=820
        report=camera_fit.fit(spec)
        self.assertEqual(report["check"]["center"]["delta"],[2.33,0])
        spec["check"]["center"][1]=[100,200]
        self.assertEqual(report["camera"],camera_fit.fit(spec)["camera"])

    def test_degenerate(self):
        for bad in ("plane","repeat","outside","nan","short"):
            s=fixture()
            if bad=="plane":
                for xyz,_ in s["points"].values():
                    xyz[0]+=.25*xyz[2]
                    xyz[2]=0
            if bad=="repeat":s["points"]["0"]=s["points"]["1"]
            if bad=="outside":s["points"]["0"][1]=[750,100]
            if bad=="nan":s["points"]["0"][0][0]=float("nan")
            if bad=="short":s["points"]={}
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                camera_fit.fit(s)

    def test_preview_and_bad_correspondence(self):
        import work
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as tmp, patch.object(mcp,"RUN_PATH",Path(tmp)/"run"), \
             patch.object(mcp,"load_env",return_value=("local","token")), \
             patch.object(work,"request",return_value=tmp) as register, \
             patch.object(mcp.Workspace,"blender_code") as send, patch.object(mcp,"show",return_value=True), \
             patch.object(render_jobs,"collect",return_value={"state":"done"}),contextlib.redirect_stdout(io.StringIO()):
            s=fixture()
            args=["proof",tmp,"--match"]
            for invalid in ("Cam","--final","--overview"):
                with self.assertRaises(ValueError):
                    mcp.run("blender",args+[json.dumps(s),invalid])
            s["points"]["0"][1]=[49,15]
            with self.assertRaisesRegex(ValueError,"Unreliable"):
                mcp.run("blender",args+[json.dumps(s)])
            register.assert_not_called()
            send.assert_not_called()
            mcp.run("blender",args+[json.dumps(fixture()),"--shading"])
            self.assertEqual(send.call_count,1)
            self.assertIn("lens_mm",send.call_args.args[0])
            self.assertNotIn("focal_px",send.call_args.args[0])

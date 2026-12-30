import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
import mcp
import technical


class LocalCompare(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.ref, self.render, self.out = [self.folder / n for n in ("ref.png", "render.png", "sheet.png")]
        Image.new("RGB", (200, 100), "orange").save(self.ref)
        Image.new("RGB", (400, 200), "blue").save(self.render)
        self.pair = [[.1,.1,.9,.9], [0,0,1,1]]
        self.spec = dict(anchors=self.pair, regions={"button":[[.18,.18,.34,.34],[.2,.1,.4,.3]]})

    def compare(self, spec):
        return technical.compare_views(self.ref, self.render, self.out, spec)

    def test_independent_cli(self):
        config = self.folder / "pairs.json"
        config.write_text(json.dumps(self.spec))
        with patch.object(mcp, "RUN_PATH", self.folder/"session"), patch.object(mcp, "load_env", side_effect=AssertionError), contextlib.redirect_stdout(io.StringIO()) as printed:
            mcp.run("review", ["compare",str(self.ref),str(self.render),str(self.out),"@"+str(config)])
        result=json.loads(printed.getvalue())
        self.assertEqual(result["regions"][0]["delta_pct"],dict(cx=10,cy=0,width=0,height=0))
        self.assertNotIn("verdict",result)
        with Image.open(self.out) as sheet:
            self.assertGreater(sheet.height,600)
            sheet.verify()

    def test_different_views_have_no_metrics(self):
        result=self.compare(dict(regions={"side":self.pair}))
        self.assertNotIn("delta_pct",result["regions"][0])
        prior=self.out.read_bytes()
        with self.assertRaises(FileExistsError):
            self.compare({})
        self.assertEqual(prior,self.out.read_bytes())

    def test_invalid_regions(self):
        for box in [[0,0,0,1], [0,0,2,1], [0,0,float("nan"),1], [0,0,True,1], [0,0,.001,.001]]:
            with self.assertRaises(ValueError):
                self.compare(dict(regions={"case":[box,self.pair[0]]}))
        self.assertFalse(self.out.exists())

    def test_failed_write_and_retry(self):
        def fail(image, dest, *args, **kwargs):
            dest.write(b"partial")
            raise OSError("interrupted")
        with patch.object(Image.Image,"save",fail),self.assertRaises(OSError):
            self.compare({})
        self.assertEqual(set(self.folder.iterdir()),{self.ref,self.render})
        self.compare({})
        self.assertTrue(self.out.exists())

    def test_mask_windows_feed_local_comparison(self):
        for path in [self.ref,self.render]:
            im=Image.new("L",(320,160))
            im.paste(255,(40,20,280,140))
            if path==self.render:
                im.paste(0,(41,21,46,26))
                im.paste(255,(291,135,296,140))
            im.save(path)
        report=technical.silhouette(self.ref.read_bytes(),self.render.read_bytes(),self.folder/"delta.png")
        self.assertGreater(report["iou"],.99)
        self.assertEqual(len(report["regions"]),2)
        output=self.compare({"regions":report["regions"]})
        self.assertEqual(len(output["regions"]),2)
        for x,y in [(43,23),(293,137)]:
            self.assertTrue(any(l<=x/320<r and t<=y/160<b for (l,t,r,b),_ in report["regions"].values()))

    def test_reject_duplicate_input(self):
        self.render.write_bytes(self.ref.read_bytes())
        with self.assertRaises(ValueError):
            self.compare({})
        self.assertFalse(self.out.exists())

import unittest, tempfile, urllib.request, os
from pathlib import Path
from unittest.mock import patch
import web_project as web


class LiveServer(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.ws=Path(temp.name).resolve()
        self.root=Path(web.desktop(self.ws,{"op":"new"})["root"])
        self.addCleanup(web.close_static,self.root)

    def call(self,op,**kw):
        return web.desktop(self.ws,dict(op=op,root=str(self.root),**kw))

    def test_static_refresh_stop(self):
        url=self.call("start")
        self.assertEqual(url,self.call("start"))
        with urllib.request.urlopen(url+"/main.js",timeout=4) as r:
            self.assertIn(b"document",r.read())
        self.assertEqual(self.call("liveStatus")["generation"],0)
        js=self.root/"main.js"
        js.write_text("console.log(42)")
        os.utime(js,(10000000,10000000))
        self.assertEqual(self.call("liveStatus")["generation"],1)
        self.assertEqual(self.call("liveStatus")["generation"],1)
        with self.assertRaises(ValueError):
            self.call("liveStop",expected="http://localhost:1111")
        self.assertEqual(self.call("liveStatus")["url"],url)
        with patch.object(os,"startfile",create=True) as open_url:
            for bad in ("//example.org","/\\other","http://example.org","/\n"):
                with self.assertRaises(ValueError):
                    self.call("liveBrowser",expected=url,path=bad)
            open_url.assert_not_called()
            self.call("liveBrowser",expected=url,path="/index.html")
            open_url.assert_called_once_with(url+"/index.html")
        self.call("liveStop",expected=url)
        self.assertFalse(self.call("liveStatus")["url"])

    def test_external_cannot_be_stopped(self):
        external=web.start(self.root)
        self.addCleanup(web.stop,external)
        url="http://"+external.host
        status=self.call("liveStatus",url=url)
        self.assertFalse(status["owned"])
        with self.assertRaises(ValueError):
            self.call("liveStop",url=url,expected=url,server=status["server"])
        with urllib.request.urlopen(url,timeout=4) as response:
            self.assertEqual(response.status,200)

    def test_different_project_and_revoke(self):
        web.grant(self.ws,"demo",dict(root=str(self.root)),dict(mode="edit",history=True))
        self.assertEqual(self.call("liveStatus",id="demo")["kind"],"static")
        other=web.desktop(self.ws,dict(op="new"))
        with self.assertRaises(ValueError):
            web.desktop(self.ws,dict(op="liveStatus",id="demo",root=other["root"]))
        self.call("revoke",id="demo")
        with self.assertRaises(ValueError):
            self.call("liveStatus",id="demo")

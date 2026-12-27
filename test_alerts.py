import unittest
from desktop.agent_alerts import Monitor, sound


class Alerts(unittest.TestCase):
    def setUp(self):
        self.m = Monitor()
        self.m.options["enabled"] = True
        self.m.signal("begin","test","a",now=0)

    def advance(self, start, end):
        for t in range(start, end+1, 3):
            self.m.tick(t)

    def test_idle_only_once_and_recovery(self):
        self.advance(0, 900)
        self.assertEqual([e["kind"] for e in self.m.events],["quiet"])
        self.m.signal("inbox","test","a",now=901)
        self.assertEqual(self.m.events[0]["kind"],"back")
        self.m.signal("finish","test","a",now=910)
        self.advance(912,1900)
        self.assertEqual(self.m.events[0]["kind"],"done")
        self.assertFalse(self.m.runs)

    def test_three_minutes(self):
        from desktop.agent_alerts import TONES
        self.m.started=True
        self.m.configure(dict(enabled=True,minutes=3,tones={"quiet":"drop","lost":"off","reply":"invalid"}))
        self.assertEqual(self.m.options["tones"],{"quiet":"drop","lost":"off"})
        self.advance(0,177)
        self.assertFalse(self.m.events)
        self.advance(180,420)
        self.assertEqual([x["kind"] for x in self.m.events],["quiet"])
        self.assertEqual(len(set(map(sound,TONES))),14)

    def test_test_is_independent_from_master_and_quiet(self):
        import sys
        from unittest.mock import patch, MagicMock
        self.m.started=True
        self.m.configure(dict(enabled=False,volume=51,audio=False,popups=False,tones={"quiet":"off"}))
        self.m.muted=999999999
        self.m.add("test")
        event,ts=self.m.outbox.get_nowait()
        self.assertTrue(self.m.eligible(event,ts))
        self.assertFalse(self.m.windows.empty())
        with patch.dict(sys.modules,{"winsound":MagicMock()}) as modules:
            self.m.play(event)
            api=modules["winsound"].PlaySound
            self.assertEqual(api.call_args.args[0],sound("orbit",51))
            self.m.options["volume"]=0
            self.m.play(event)
            self.assertEqual(api.call_count,1)

    def test_no_stale_pause_after_final_and_independent_channels(self):
        self.m.started=True
        self.m.configure(dict(enabled=True,minutes=3,popups=False,disabled=["reply"]))
        self.m.signal("reply","test","a",now=0)
        self.assertTrue(self.m.outbox.empty())
        self.m.signal("request_finish","test","a",now=1)
        self.m.signal("inbox","test","a",now=5)
        self.advance(6,300)
        self.assertEqual([x["kind"] for x in self.m.events],["done","reply"])
        self.assertTrue(self.m.windows.empty())
        self.assertEqual(self.m.outbox.qsize(),1)
        self.m.signal("mark","test","a",now=301)
        self.advance(303,540)
        self.assertEqual(self.m.events[0]["kind"],"quiet")

    def test_priority_and_separate_task_throttling(self):
        self.m.options["updates"]=True
        self.m.add("image","a",now=1)
        self.m.add("progress","a",now=2)
        self.m.add("progress","b",now=2)
        self.m.add("lost",now=3)
        self.assertEqual(self.m.windows.qsize(),3)
        self.assertEqual(self.m.windows.get_nowait()[2]["kind"],"lost")
        self.assertEqual(self.m.outbox.qsize(),3)

    def test_long_call(self):
        self.m.signal("start",run="a",now=0)
        self.advance(0, 1797)
        self.assertFalse(self.m.events)
        self.m.tick(1800)
        self.assertEqual(self.m.events[0]["kind"],"long")
        self.m.signal("end",run="a",now=1801)
        self.assertFalse(self.m.runs["test"]["warning"])

    def test_restart_sleep_and_old_run(self):
        self.m.signal("resume","test","b",now=30)
        self.m.signal("finish","test","a",now=32)
        self.m.tick(40)
        self.m.tick(4000)
        self.assertFalse(self.m.events)
        self.m.reset()
        self.m.signal("lost")
        self.assertFalse(self.m.events)

    def test_muted_and_distinct(self):
        self.m.muted=600
        self.m.signal("block","test","a",now=3)
        self.assertTrue(self.m.outbox.empty())
        self.assertEqual(self.m.events[0]["kind"],"blocked")
        self.assertEqual(len({sound(k) for k in ("done","quiet","reply")}),3)
        self.assertEqual(sound("test"),sound("quiet"))

    def test_rich_waveforms_and_duration(self):
        import io, sys, wave
        from pathlib import Path
        from desktop import agent_alerts
        desk_dir = str(Path(__file__).resolve().parent / "desktop")
        if desk_dir not in sys.path:
            sys.path.insert(0, desk_dir)
        import signal_design

        tones = dict(agent_alerts.TONES)
        wavs = {}
        for w in signal_design.WAVES:
            pulses = signal_design.validate(
                {"pulses": [{"t": 0, "hz": 300, "end_hz": 900, "dur": 180, "wave": w, "gain": 0.9}]},
                duration_ms=400,
            )
            name = f"ai_{w}"
            tones[name] = {
                "duration": 0.4,
                "pulses": [dict(t=p["t"] / 1000.0, hz=p["hz"], end_hz=p["end_hz"], dur=p["dur"] / 1000.0, wave=p["wave"], gain=p["gain"]) for p in pulses],
            }
            old = agent_alerts.TONES.get(name)
            agent_alerts.TONES[name] = tones[name]
            try:
                data = sound(name, volume=100)
                with wave.open(io.BytesIO(data), "rb") as wf:
                    self.assertEqual(wf.getframerate(), 22050)
                    self.assertAlmostEqual(wf.getnframes() / 22050, 0.4, places=2)
                wavs[w] = data
            finally:
                if old is None:
                    agent_alerts.TONES.pop(name, None)
                else:
                    agent_alerts.TONES[name] = old
        self.assertEqual(len(set(wavs.values())), 6)

    def test_designer_duration_validation_and_delete(self):
        import json, sys, tempfile, time
        from pathlib import Path
        from desktop import agent_alerts
        desk_dir = str(Path(__file__).resolve().parent / "desktop")
        if desk_dir not in sys.path:
            sys.path.insert(0, desk_dir)
        import signal_design

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "signals.json"
            tones = dict(agent_alerts.TONES)
            seen = []

            def fake_send(key, body):
                seen.append(body)
                return {
                    "content": [{
                        "text": json.dumps({
                            "pulses": [
                                {"t": 0, "hz": 440, "end_hz": 880, "dur": 400, "wave": "bell", "gain": 0.8},
                                {"t": 2000, "hz": 660, "end_hz": 330, "dur": 500, "wave": "noise", "gain": 0.7},
                            ]
                        })
                    }]
                }

            d = signal_design.Designer(path, tones, lambda: "test-key", send=fake_send)
            for bad in (0.05, 4.1, "abc", 0):
                with self.assertRaises(ValueError):
                    d.handle({"prompt": "test sound", "duration": bad})

            res = d.handle({"prompt": "long bell glide", "duration": "3.5"})
            self.assertTrue(res.get("busy"))
            for _ in range(50):
                st = d.handle({})
                if not st.get("busy"):
                    break
                time.sleep(0.02)
            created = st["created"]
            self.assertEqual(st["durations"][created], 3500)
            self.assertEqual(seen[0]["temperature"], 1.0)
            self.assertIn("Variation seed:", seen[0]["messages"][0]["content"])
            self.assertIn(created, tones)
            self.assertAlmostEqual(tones[created]["duration"], 3.5, places=2)

            # Deletion removes from both items and tones
            after = d.handle({"remove": created})
            self.assertNotIn(created, after["items"])
            self.assertNotIn(created, tones)

            # Legacy [[ms, hz]] entry loads cleanly
            leg_id = "ai_0123456789ab"
            path.write_text(json.dumps({leg_id: {"title": "old", "pulses": [[0, 600], [150, 900]]}}), "utf8")
            d2 = signal_design.Designer(path, tones, lambda: "test-key", send=fake_send)
            self.assertIn(leg_id, d2.items)
            self.assertIn(leg_id, tones)
            self.assertIsInstance(tones[leg_id], list)

            # Fractional seconds 0.25 and 4.0 pass validation
            p25 = signal_design.validate({"pulses": [{"t": 0, "hz": 500, "dur": 100, "wave": "triangle"}]}, 250)
            p40 = signal_design.validate({"pulses": [{"t": 3900, "hz": 500, "dur": 100, "wave": "saw"}]}, 4000)
            self.assertEqual(p25[0]["end_hz"], 500)
            self.assertEqual(p40[0]["t"], 3900)

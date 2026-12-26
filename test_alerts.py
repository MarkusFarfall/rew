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
        self.assertEqual(len(set(map(sound,TONES))),6)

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

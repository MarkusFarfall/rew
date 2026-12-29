import io
import json
import sys
import tempfile
import time
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import sessions
import work

sys.path.insert(0, str(Path(__file__).parent / "desktop"))
import critic
import critic_frames
import critic_journal
from companion import connection


def reply(verdict="fix", summary="Есть дефект", new=(), old=(), **usage):
    body = dict(verdict=verdict, summary=summary, new=list(new), old=list(old))
    return dict(
        content=[dict(type="text", text=json.dumps(body, ensure_ascii=False))],
        usage=usage or dict(input_tokens=100, output_tokens=20),
    )


def remark(text="Ножка висит", frame=1, check="Вид спереди"):
    return dict(frame=frame, text=text, check=check)


class StageChecks(unittest.TestCase):
    def test_stage_focus(self):
        self.assertIn("Силуэт",critic.stage_focus("blockout v1"))
        self.assertIn("Итоговая",critic.stage_focus("финал после блокинга"))
        self.assertIn("фактур",critic.stage_focus("materials 2"))

    def test_previous_version(self):
        pairs={}
        eligible={"renders/v1_side.png":"a","renders/v2_side.png":"b",
                  "renders/v4_side.png":"future","renders/v2_top.png":"wrong",
                  "exports/v2_side.png":"other","renders/v2_front.png":"same"}
        critic.previous_views([{"name":"renders/v3_side.png","sha":"new"},
                               {"name":"renders/v3_front.png","sha":"same"}], eligible, pairs)
        self.assertEqual(pairs,{"renders/v3_side.png":dict(name="renders/v2_side.png",sha="b",after="renders/v3_side.png")})
        pairs["renders/v3_side.png"]={"name":"override"}
        critic.previous_views([{"name":"renders/v3_side.png"}],eligible,pairs)
        self.assertEqual(pairs["renders/v3_side.png"]["name"],"override")


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "exchange" / "renders").mkdir(parents=True)
        self.db = self.root / "projects.sqlite3"
        self.journal = work.Journal(self.db)
        self.run_id = "a" * 32
        self.rev = 1
        self.start("room", self.run_id)
        p = patch.object(sessions, "STUDIO_APPROVAL", True)
        p.start()
        self.addCleanup(p.stop)
        self.prefs(mode="auto")
        self.colors = 0

    def start(self, name, run, **spec):
        out = self.journal.dispatch(
            dict(op="begin", id=name, spec=dict(mode="edit", history=True, task="Build a chair", **spec), run=run)
        )
        self.rev = out["rev"]

    def prefs(self, **kw):
        critic.panel(self.db, dict(id="room", prefs=dict(critic.DEFAULT, **kw)))

    def png(self, rel, size=(64, 48)):
        from PIL import Image

        self.colors += 1
        path = self.root / "exchange" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        im=Image.new("RGB", size, (self.colors * 37 % 256, self.colors * 11 % 256, 90))
        im.paste("white",(0,0,max(1,size[0]//2),max(1,size[1]//2)))
        im.save(path, "PNG")
        return rel

    def renders(self, count, prefix="r"):
        return [self.png(f"renders/{prefix}{i:02}.png") for i in range(count)]

    def mark(self, frames=None, op="mark", **extra):
        data = dict(verified="checked", next="continue", **extra)
        if frames is not None:
            data["review_frames"] = frames
        out = self.journal.dispatch(dict(id="room", op=op, run=self.run_id, rev=self.rev, data=data))
        self.rev = out["rev"]
        return out

    def check(self, send=None, key="fake", **kw):
        send = send or Mock(return_value=reply("pass", "Всё хорошо"))
        critic.review(self.db, self.root, lambda: key, send, **kw)
        return send

    def summary(self, rev=None):
        return self.journal.dispatch(dict(id="room", op="summary", critic_rev=rev or self.rev))

    def inbox(self):
        return self.journal.dispatch(dict(id="room", op="inbox", run=self.run_id))

    def post_image(self, name):
        self.colors += 1
        self.journal.dispatch(
            dict(id="room", op="post", run=self.run_id, kind="image", text=name, nonce=f"{self.colors:024x}")
        )

    def panel(self, **kw):
        return critic.panel(self.db, dict(id="room", **kw))

    def open_remarks(self):
        return [r for r in self.panel()["remarks"] if r["state"] == "open"]

    def sent_text(self, send, index=-1):
        return send.call_args_list[index][0][1]["messages"][0]["content"][0]["text"]

    def images(self, send, index=-1):
        return [b for b in send.call_args_list[index][0][1]["messages"][0]["content"] if b["type"] == "image"]


class Journal(Base):
    def apply(self, check, added, trigger="mark", new=(), old=(), auto=True):
        with connection(self.db) as db:
            critic_journal.apply(
                db, "room", check, trigger,
                [dict(name="renders/a.png", sha=str(check), added=added)],
                dict(verdict="fix", summary="", new=list(new), old=list(old)),
                auto,
            )

    def state(self):
        return self.panel()["remarks"][0]["state"]

    def test_disputed_after_two_counted_still(self):
        self.apply(1, time.time(), new=[remark()])
        rid = self.open_remarks()[0]["id"]
        still = [dict(id=rid, status="still")]
        self.inbox()
        self.apply(2, time.time() + 1, old=still)
        self.assertEqual(self.state(), "open")
        self.inbox()
        self.apply(3, time.time() + 2, old=still)
        self.assertEqual(self.state(), "disputed")

    def test_still_without_new_frames_or_manual_not_counted(self):
        before = time.time() - 100
        self.apply(1, before, new=[remark()])
        still = [dict(id=self.open_remarks()[0]["id"], status="still")]
        for check in (2, 3, 4):
            self.apply(check, before, old=still)
        for check in (5, 6, 7):
            self.apply(check, time.time() + 5, trigger="manual", old=still)
        self.assertEqual(self.state(), "open")

    def test_unreleased_still_not_counted(self):
        self.apply(1, time.time(), new=[remark()], auto=False)
        still = [dict(id=self.open_remarks()[0]["id"], status="still")]
        for check in (2, 3, 4):
            self.apply(check, time.time() + 5, old=still, auto=False)
        self.assertEqual(self.state(), "open")

    def test_limits_8_open_5_new(self):
        many = [remark(f"Дефект {i}") for i in range(7)]
        self.apply(1, time.time(), new=many)
        self.assertEqual(len(self.open_remarks()), 5)
        self.apply(2, time.time(), new=many + [remark("Новый дефект")])
        self.assertEqual(len(self.open_remarks()), 8)

    def test_dismiss_reopen_release(self):
        self.apply(1, time.time(), new=[remark()], auto=False)
        rid = self.open_remarks()[0]["id"]
        with connection(self.db) as db:
            self.assertEqual(critic_journal.for_agent(db, "room"), [])
            critic_journal.act(db, "room", rid, "release")
            self.assertTrue(critic_journal.untold(db, "room"))
            self.assertEqual(critic_journal.for_agent(db, "room")[0]["id"], rid)
            self.assertFalse(critic_journal.untold(db, "room"))
            critic_journal.act(db, "room", rid, "dismiss")
            self.assertEqual(critic_journal.for_agent(db, "room"), [])
            critic_journal.act(db, "room", rid, "reopen")
            self.assertTrue(critic_journal.untold(db, "room"))

    def test_migrates_old_tables(self):
        with connection(self.db) as db:
            for table in ("critic_settings", "critiques", "critic_remarks", "critic_frames"):
                db.execute("DROP TABLE IF EXISTS " + table)
            db.execute("CREATE TABLE critic_settings(task TEXT PRIMARY KEY,prefs TEXT,spent INTEGER DEFAULT 0)")
            db.execute("CREATE TABLE critiques(task TEXT,rev INTEGER,stage TEXT,round INTEGER,state TEXT,answer TEXT,cost INTEGER,created REAL)")
            old = json.dumps(dict(mode="major", rounds=2, wait=20, budget=70000, images=True, technical=True))
            db.execute("INSERT INTO critic_settings VALUES('room',?,500)", (old,))
            db.execute("INSERT INTO critiques VALUES('room',1,'Этап',1,'fix','FIX\nстарое',5,1.0)")
        state = self.panel()
        self.assertEqual(state["prefs"]["mode"], "auto")
        self.assertEqual(state["prefs"]["budget"], 70000)
        self.assertEqual(state["spent"], 500)
        self.assertEqual(state["history"][0]["answer"], "FIX\nстарое")
        self.assertEqual(state["remarks"], [])

    def test_old_modes_map(self):
        for stored, expected in (
            (dict(mode="all"), "auto"),
            (dict(mode="final"), "auto"),
            (dict(mode="all", images=False), "manual"),
            (dict(mode="manual"), "manual"),
            (dict(mode="off"), "off"),
        ):
            with connection(self.db) as db:
                db.execute("UPDATE critic_settings SET prefs=?", (json.dumps(stored),))
                self.assertEqual(critic.config(db, "room")[0]["mode"], expected, stored)


class Frames(Base):
    def test_register_validates_and_hashes(self):
        good = self.png("renders/a.png")
        (self.root / "exchange" / "renders" / "note.txt").write_text("x")
        bad = ["renders/missing.png", "../secret.png", "renders/note.txt", None, 7, good]
        with connection(self.db) as db:
            exch = self.root / "exchange"
            self.assertEqual(critic_frames.register(db, exch, "room", [good] + bad, "result"), [good])
            self.assertEqual(critic_frames.register(db, exch, "room", "renders/a.png", "result"), [])
            first = critic_frames.fresh(db, "room")[0]
            critic_frames.register(db, exch, "room", [good], "result")
            self.assertEqual(critic_frames.fresh(db, "room")[0]["added"], first["added"])
            self.png(good, (80, 60))
            critic_frames.register(db, exch, "room", [good], "result")
            self.assertNotEqual(critic_frames.fresh(db, "room")[0]["sha"], first["sha"])

    def test_sheets_skip_broken_downscale_huge(self):
        from PIL import Image

        (self.root / "exchange" / "renders" / "broken.png").write_bytes(b"not an image")
        names = [self.png("renders/good.png"), self.png("renders/huge.png", (7680, 4320)), "renders/broken.png"]
        rows = [dict(name=n, sha="", added=0) for n in names]
        jpegs, used, refs, skipped = critic_frames.sheets(self.root / "exchange", rows, [])
        self.assertEqual([r["name"] for r in used], ["renders/good.png", "renders/huge.png"])
        self.assertEqual(skipped, ["renders/broken.png"])
        self.assertEqual(refs, [])
        self.assertEqual(len(jpegs), 1)
        with Image.open(io.BytesIO(__import__("base64").b64decode(jpegs[0]))) as sheet:
            self.assertLessEqual(sheet.width, 1536)


class Checks(Base):
    def test_agent_refs_are_opt_in_task_scoped_and_paired(self):
        import hashlib
        path=self.root/"exchange"/self.png("references/room/original.png")
        ref=hashlib.sha256(path.read_bytes()).hexdigest()+".png"
        path.rename(self.root/"exchange"/ref)
        other=self.png("references/another/object.png")
        for i,enabled in enumerate((False,True)):
            self.prefs(mode="auto",agent_refs=enabled)
            a,b=self.renders(2,"pair"+str(i))
            self.mark([a,b],checkpoints={"review":{"pairs":{a:ref,b:other}}})
            send=self.check()
            text=self.sent_text(send)
            self.assertEqual("R1: "+ref in text,enabled)
            self.assertEqual("↔ R1" in text,enabled)
            self.assertNotIn("R2: "+other,text)
            self.assertEqual(len(self.images(send)),2 if enabled else 1)

    def test_changed_agent_original_is_not_sent(self):
        self.prefs(mode="auto",agent_refs=True)
        name=self.png("references/room/spare.png")
        frame=self.renders(1)[0]
        self.mark([frame],checkpoints={"review":{"pairs":{frame:name}}})
        self.png(name)
        sent=self.check()
        self.assertEqual(len(self.images(sent)),1)
        self.assertNotIn("R1: "+name,self.sent_text(sent))
        self.assertNotEqual(self.panel()["history"][0]["state"],"pass")

    def test_multigroup_evidence_indices(self):
        part=dict(verdict="pass",summary="ok",new=[],old=[dict(id=42,status="not_visible")])
        second=dict(part,old=[dict(id=42,status="fixed",frame=2)])
        merged=critic.merge_reports([(0,part),(8,second)])
        self.assertEqual(merged["old"],[dict(id=42,status="fixed",frame=10)])

    def test_summary_keeps_all_groups_and_stable_numbers(self):
        part=dict(verdict="fix",summary="На кадре 6 пропала кнопка. "+"другое "*80,
            views={"6":"Кадр 6 · слот 6 · R6"},frame_count=8,old=[],
            new=[dict(frame=6,text="Сбой на кадре 6",check="Frame 6")])
        merged=critic.merge_reports([(0,part),(8,part),(16,part)])
        self.assertLessEqual(len(merged["summary"]),500)
        for n in (6,14,22):
            self.assertIn(f"№ {n}",merged["summary"])
            self.assertIn(f"На кадре {n}",merged["summary"])
            self.assertEqual(merged["views"][str(n)],f"Кадр {n} · слот 6 · R6")
        self.assertEqual([item["frame"] for item in merged["new"]],[6,14,22])
        self.assertEqual(merged["new"][1]["check"],"Frame 14")
        self.assertNotIn("frame_count",critic.merge_reports([(0,part)]))

    def test_optional_framing_is_not_a_repair(self):
        self.mark(self.renders(1))
        self.check(Mock(return_value=reply("fix","Дефектов нет",new=[dict(remark(),severity="suggestion")])))
        self.assertEqual(self.open_remarks(),[])
        self.assertEqual(self.panel()["history"][0]["state"],"pass")

    def test_profile_evidence(self):
        focus=self.panel()["focus"]
        self.panel(profile=focus["profile"],focusNote="Сверь крепления")
        image=self.renders(1)
        self.mark(image,checkpoints={"review":{"features":["Профиль арки"],"tests":["Зазор 4 мм"]},"private":"NEVER_SEND"})
        text=self.sent_text(self.check())
        for word in ("Сверь крепления","Зазор 4 мм","Профиль арки"):
            self.assertIn(word,text)
        self.assertNotIn("NEVER_SEND",text)
        with connection(self.db) as db:
            car=critic.focus_data(db,{"task":"Mercedes G4"})
            self.assertIn("нишу",car["rule"])
            self.assertFalse(car["note"])
        self.mark(self.renders(1,"next"))
        self.assertNotIn("Зазор 4 мм",self.sent_text(self.check()))
        self.assertFalse(self.panel(profile=focus["profile"],focusNote="")["focus"]["note"])

    def test_no_fix_without_matching_view(self):
        self.mark(self.renders(1))
        self.check(Mock(return_value=reply(new=[remark()])))
        rid=self.open_remarks()[0]["id"]
        self.mark(self.renders(2,"after"))
        self.check(Mock(return_value=reply("pass","ok",old=[dict(id=rid,status="fixed")])))
        self.assertEqual(self.open_remarks()[0]["id"],rid)

    def test_select_glm(self):
        import companion
        self.prefs(mode="auto", model=critic.GLM)
        self.mark(self.renders(4))
        send=self.check()
        body=send.call_args.args[1]
        self.assertEqual(body["model"],critic.GLM)
        content=companion.chat_payload(body)["messages"][1]["content"]
        self.assertTrue(content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,"))
        usage=dict(input_tokens=2000,output_tokens=400)
        self.assertEqual(critic.usage_cost(usage,critic.GLM),500)
        self.assertEqual(critic.usage_cost(usage),400)
        spent=self.panel()["spent"]
        self.prefs(mode="manual",model=critic.MODEL)
        self.assertEqual(self.panel()["spent"],spent)
        with self.assertRaises(ValueError):
            self.prefs(mode="auto",model="unknown")

    def test_review_notifications(self):
        notify = Mock()
        self.mark(self.renders(1))
        self.check(notify=notify)
        self.check(notify=notify)
        notify.assert_called_once()
        self.assertEqual(notify.call_args.args[:2], ("critic_ok", "room"))
        self.panel(check=True)
        self.check(Mock(side_effect=TimeoutError()), notify=notify)
        self.assertEqual(notify.call_args.args[0], "critic_error")
        self.assertIn("Списание", notify.call_args.args[2])
        self.assertEqual(notify.call_count, 2)
        history = self.panel()["history"]
        self.assertEqual(history[0]["model"],critic.MODEL)
        self.assertIsInstance(history[0]["elapsedMs"],int)
        self.panel(check=True)
        self.check(Mock(return_value=reply(new=[remark()])), notify=notify)
        self.assertEqual(notify.call_args.args[0], "critic_fix")

    def test_review_timeout_scales_with_sheets(self):
        from companion import response_timeout
        for n, expected in [(0,45),(1,45),(5,125),(9,150)]:
            body = dict(messages=[dict(content=[dict(type="image")]*n)])
            self.assertEqual(response_timeout(body,45), expected)

    def test_20_frames_one_review_three_calls(self):
        names = self.renders(20)
        out = self.mark(names)
        self.assertEqual(out["critic"]["state"], "pending")
        self.assertEqual(out["critic"]["wait"], 22)
        send = self.check()
        self.assertEqual(send.call_count, 3)
        text = " ".join(self.sent_text(send,i) for i in range(3))
        for name in names:
            self.assertIn(name, text)
        self.assertEqual([len(self.images(send,i)) for i in range(3)], [2,2,1])
        self.assertEqual(self.panel()["status"]["new"], 0)

    def test_30_frames_remainder_next(self):
        names = self.renders(30)
        self.mark(names)
        send = self.check()
        self.assertEqual(self.panel()["status"]["new"], 6)
        self.assertEqual(self.mark()["critic"]["state"], "pending")
        self.check(send)
        self.assertEqual(send.call_count, 4)
        self.assertEqual(self.panel()["status"]["new"], 0)

    def test_preview_after_review_frames_is_checked(self):
        self.mark(self.renders(1))
        self.check()
        self.post_image(self.png("preview.png"))
        send = self.check()
        self.assertIn("preview.png", self.sent_text(send))
        self.assertNotIn("renders/r00.png", self.sent_text(send))

    def test_no_graphics_no_call_one_reminder(self):
        out = self.mark()
        self.assertEqual(out["critic"]["state"], "no_frames")
        self.assertIn("игнорируй", out["critic"]["answer"])
        self.assertNotIn("critic", self.mark())
        send = self.check()
        send.assert_not_called()
        self.assertEqual(self.inbox(), [])

    def test_previews_collapse_into_one_check(self):
        for name in ("a.png", "b.png", "c.png"):
            self.post_image(self.png(name))
        send = self.check(debounce=True)
        send.assert_not_called()
        self.assertEqual(self.mark()["critic"]["state"], "pending")
        self.check(send, debounce=True)
        self.assertEqual(send.call_count, 1)
        for name in ("a.png", "b.png", "c.png"):
            self.assertIn(name, self.sent_text(send))
        self.assertEqual(len(self.panel()["history"]), 1)

    def test_preview_waits_for_quiet(self):
        self.post_image(self.png("a.png"))
        send = Mock(return_value=reply("pass"))
        self.check(send, debounce=True)
        send.assert_not_called()
        with connection(self.db) as db:
            db.execute("UPDATE critiques SET created=created-61")
        self.check(send, debounce=True)
        self.assertEqual(send.call_count, 1)

    def test_unnamed_exchange_images_not_sent(self):
        self.png("stray.png")
        self.png("renders/other_task.png")
        self.mark([self.png("renders/mine.png")])
        send = self.check()
        text = self.sent_text(send)
        self.assertIn("renders/mine.png", text)
        self.assertNotIn("stray.png", text)
        self.assertNotIn("other_task.png", text)

    def test_references_on_separate_sheet(self):
        self.start("vis", "b" * 32, files=[self.png("references/ref.png")])
        critic.panel(self.db, dict(id="vis", prefs=dict(critic.DEFAULT, mode="auto")))
        self.journal.dispatch(dict(id="vis", op="mark", run="b" * 32, rev=self.rev, data=dict(
            verified="v", next="n", review_frames=[self.png("renders/v.png")])))
        send = self.check()
        self.assertIn("R1: references/ref.png", self.sent_text(send))
        self.assertEqual(len(self.images(send)), 2)

    def test_simple_builder_refs(self):
        image=self.png("references/target.png")
        self.start("builder","c"*32,refs=[image])
        data=critic.panel(self.db,dict(id="builder"))
        self.assertEqual(data["references"],1)
        self.assertEqual(data["frames"][0]["name"],image)
        self.assertEqual(data["selected"],0)
        self.assertEqual(data["history"],[])

    def test_parse_variants(self):
        self.assertEqual(critic.parse("FIX. щель у двери", 1)["verdict"], "fix")
        self.assertEqual(critic.parse("FIX. щель у двери", 1)["summary"], "щель у двери")
        self.assertEqual(critic.parse("**Вердикт: FIX**\nщель", 1)["verdict"], "fix")
        self.assertEqual(critic.parse("PASS — всё хорошо", 1)["verdict"], "pass")
        wrapped = critic.parse('```json\n{"verdict":"PASS","summary":"ок"}\n```', 1)
        self.assertEqual((wrapped["verdict"], wrapped["new"], wrapped["old"]), ("pass", [], []))
        self.assertIsNone(critic.parse("Кажется, стул неплох", 1))

    def test_wrong_types_in_model_json(self):
        parsed = critic.parse(json.dumps(dict(
            verdict="fix", summary=5, new=[dict(frame="2", text="щель"), dict(frame=99, text="скос"), "x", dict(text="")],
            old=[dict(id="4", status="fixed"), dict(id=None, status="still"), dict(id=1, status="maybe")])), 3)
        self.assertEqual([(n["frame"], n["text"]) for n in parsed["new"]], [(2, "щель"), (None, "скос")])
        self.assertEqual(parsed["old"], [dict(id=4, status="fixed")])
        self.assertEqual(critic.parse('{"verdict":"fix","new":"x","old":7}', 1)["new"], [])

    def test_unparsed_answer_not_delivered(self):
        self.mark(self.renders(1))
        self.check(Mock(return_value=dict(content=[dict(type="text", text="Кажется неплохо")], usage={})))
        self.assertNotIn("Кажется", json.dumps(self.summary(), ensure_ascii=False))
        self.assertIn("Кажется", self.panel()["history"][0]["answer"])

    def test_cost_counts_cache_tokens(self):
        self.mark(self.renders(1))
        self.check(Mock(return_value=reply("pass", input_tokens=100, cache_creation_input_tokens=1000,
                                           cache_read_input_tokens=200, output_tokens=20)))
        self.assertEqual(self.panel()["spent"], 147)

    def fail(self, error):
        self.mark(self.renders(1))
        self.check(Mock(side_effect=error))
        return self.panel()

    def test_cache_hourly_pricing(self):
        self.assertEqual(critic.usage_cost(dict(input_tokens=4,output_tokens=1061,cache_creation_input_tokens=5918)),1271)
        self.assertEqual(critic.usage_cost(dict(cache_creation_input_tokens=1000,cache_creation=dict(ephemeral_1h_input_tokens=1000))),200)

    def test_bad_key_refunds(self):
        state = self.fail(urllib.error.HTTPError("u", 401, "no", {}, None))
        self.assertEqual(state["spent"], 0)
        self.assertIn("Ключ", state["status"]["error"])

    def test_no_network_refunds(self):
        state = self.fail(urllib.error.URLError("offline"))
        self.assertEqual(state["spent"], 0)
        self.assertEqual(state["status"]["new"], 1)

    def test_failed_round_with_old_remarks_and_manual_retry(self):
        self.mark(self.renders(2))
        self.check(Mock(return_value=reply(new=[remark()])))
        current = self.renders(3, "next")
        self.mark(current)
        self.check(Mock(side_effect=ValueError("private provider data")))
        panel = self.panel()
        self.assertIn("Проверка не удалась", panel["status"]["text"])
        self.assertNotIn("private", panel["status"]["error"])
        self.assertEqual(self.mark()["critic"]["state"], "error")
        retry = panel["history"][0]["id"]
        self.panel(check=True, retry=retry)
        with self.assertRaises(ValueError):
            self.panel(check=True, retry=retry)
        self.check()
        self.assertEqual(self.panel()["history"][0]["names"], current)

    def test_glm_text_blocks_and_missing_content(self):
        import io, companion
        from unittest.mock import patch
        self.prefs(mode="auto", model=critic.GLM)
        for i, (content, state) in enumerate([
            (None, "error"), ([dict(type="text", text=reply("pass")["content"][0]["text"])], "pass")
        ]):
            self.mark(self.renders(1, str(i)))
            raw = dict(choices=[dict(message=dict(content=content), finish_reason="stop")])
            with patch.object(companion.nyx_network, "generation", return_value=io.BytesIO(json.dumps(raw).encode())):
                self.check(send=companion.request)
            self.assertEqual(self.panel()["history"][0]["state"], state)

    def test_timeout_keeps_reserve(self):
        state = self.fail(TimeoutError())
        self.assertGreater(state["spent"], 0)
        self.assertEqual(state["status"]["new"], 0)
        self.assertNotIn("critic",self.mark())
        self.panel(check=True)
        self.assertTrue(self.panel()["status"]["busy"])

    def test_budget(self):
        self.prefs(mode="auto", budget=1)
        self.mark(self.renders(1))
        send = self.check()
        send.assert_not_called()

    def test_bad_review_frames_never_fail(self):
        for value in ("renders/a.png", 5, [None, 3, {}, "../x.png", "renders/none.png"]):
            out = self.mark(value)
            self.assertEqual(out["data"]["state"], "active")

    def test_file_removed_before_check(self):
        names = self.renders(2)
        self.mark(names)
        (self.root / "exchange" / names[0]).unlink()
        send = self.check()
        self.assertEqual(send.call_count, 1)
        self.assertIn(names[0], self.panel()["history"][0]["note"])

    def test_manual_check_resends_seen_frames(self):
        self.prefs(mode="manual")
        self.assertNotIn("critic", self.mark(self.renders(2)))
        send = self.check()
        send.assert_not_called()
        self.panel(check=True)
        self.check(send)
        self.panel(check=True)
        self.check(send)
        self.assertEqual(send.call_count, 2)
        self.assertIn("renders/r00.png", self.sent_text(send))

    def test_excluded_frame_not_sent_and_user_add(self):
        names = self.renders(2)
        self.mark(names)
        self.panel(exclude=names[0], role="result", off=True)
        self.panel(add=[self.png("renders/user.png")], role="result")
        send = self.check()
        text = self.sent_text(send)
        self.assertNotIn(names[0], text)
        self.assertIn("renders/user.png", text)
        with self.assertRaises(ValueError):
            self.panel(add=["renders/none.png"], role="result")


class LargeReviews(Base):
    def test_partial_coverage_does_not_pass(self):
        names = self.renders(20)
        self.mark(names)
        self.check()
        self.assertEqual(self.summary()["state"],"unknown")
        self.assertIn("0 из 20",self.panel()["history"][0]["note"])

    def test_detail_on_second_sheet_and_skips(self):
        names = self.renders(19) + [self.png("renders/big.png",(7680,4320))]
        self.png("renders/broken.png")
        root = self.root / "exchange" / "renders"
        (root / "broken.png").write_bytes(b"bad")
        (root / "copy.png").write_bytes((root / "r00.png").read_bytes())
        self.mark(["renders/copy.png","renders/broken.png"]+names)
        def group(start,count):
            return dict(content=[dict(type="text",text=json.dumps(dict(verdict="fix",
                new=[remark("Последний кадр",count)] if start+count==20 else [],
                views=[dict(frame=i,seen=f"Ракурс {start+i}") for i in range(1,count+1)])))])
        send=self.check(Mock(side_effect=[group(0,7),group(7,8),group(15,5)]))
        self.assertEqual(send.call_count,3)
        history=self.panel()["history"][0]
        self.assertEqual(history["names"],names)
        self.assertEqual(history["views"]["20"],"Ракурс 20")
        self.assertIn("broken.png",history["note"])
        self.assertEqual(self.summary()["remarks"][0]["frame"],"renders/big.png")

    def test_groups_resume_after_timeout(self):
        names=self.renders(18)
        self.mark(names)
        self.check(Mock(side_effect=[reply(new=[remark()]),TimeoutError()]))
        entry=self.panel()["history"][0]
        self.assertEqual(entry["state"],"error")
        self.assertEqual(entry["retryNames"],names[8:])
        phases = {f["name"]:f["phase"] for f in self.panel()["frames"]}
        self.assertEqual(phases[names[0]],"fix")
        self.assertEqual(phases[names[10]],"error")
        self.assertEqual(len(self.open_remarks()),1)
        self.panel(check=True,retry=entry["id"])
        sent=self.check()
        self.assertEqual(sent.call_count,2)
        self.assertNotIn(names[0],self.sent_text(sent,0))

    def test_frame_overwritten_during_send(self):
        names=self.renders(1)
        self.mark(names)
        def replace(key,body):
            self.png(names[0])
            return reply(new=[remark()])
        self.check(replace)
        self.assertEqual(self.panel()["status"]["new"],1)
        self.assertEqual(self.panel()["history"][0]["state"],"unknown")
        self.assertFalse(self.open_remarks())

    def test_retry_does_not_send_different_bytes(self):
        names=self.renders(1)
        self.mark(names)
        self.check(Mock(side_effect=TimeoutError()))
        entry=self.panel()["history"][0]
        self.png(names[0])
        with self.assertRaises(ValueError):
            self.panel(check=True,retry=entry["id"])
        self.assertEqual(self.panel()["frames"][0]["phase"],"stale")

    def test_only_opted_in_fallback(self):
        class Keys:
            def for_model(self,model):
                return type("Route",(),dict(alternate=critic.GLM))()
        for opt in (False,True):
            self.prefs(mode="auto",retry_paid=opt)
            self.mark(self.renders(1,str(opt)))
            send=Mock(side_effect=[urllib.error.HTTPError("",502,"",{},None),reply()])
            critic.review(self.db,self.root,Keys(),send)
            self.assertEqual(send.call_count,1+int(opt))
            if opt:
                self.assertEqual(send.call_args.args[1]["model"],critic.GLM)
                self.assertIn("обеих",self.panel()["history"][0]["note"])

    def test_await_review_exits_on_result(self):
        path=self.root/"run"
        path.write_text(json.dumps(dict(id="room",rev=2,run=self.run_id)))
        send=Mock(side_effect=[dict(state="running"),dict(state="fix")])
        with patch("sessions.time.sleep") as pause,redirect_stdout(io.StringIO()) as out:
            sessions.cli(["await-review","60"],path,send,None)
        self.assertEqual(json.loads(out.getvalue())["state"],"fix")
        pause.assert_called_once()
        self.assertEqual(send.call_count,2)

    def test_work_after_finish_invalidates_approval(self):
        self.mark(op="finish")
        sessions.record(self.journal,self.run_id,"blender",json.dumps(dict(method="tools/call",params=dict(name="execute_blender_code"))))
        data=self.journal.dispatch(dict(id="room",op="summary"))["data"]
        self.assertNotIn("close_request",data)
        self.assertTrue(data["continued_after_finish"])

    def test_stage_scoped_auto_and_explicit_manual(self):
        old=self.renders(3,"old")
        self.mark(old,review_stage="v5")
        self.check()
        for n in old:self.png(n)
        self.mark()
        self.check().assert_not_called()
        fresh=self.renders(2,"fresh")
        self.mark(fresh,review_stage="v6",review_total=17)
        out=reply()
        out["content"][0]["text"]=json.dumps(dict(verdict="pass",views=[dict(frame=i,seen="ok") for i in (1,2)]))
        sent=self.check(Mock(return_value=out))
        self.assertNotIn("old00",self.sent_text(sent))
        info=self.panel()
        self.assertEqual(info["coverage"]["described"],2)
        self.assertEqual(info["coverage"]["missing"],15)
        self.panel(check=True,current=True)
        self.assertNotIn("old00",self.sent_text(self.check()))
        self.mark()
        self.check().assert_not_called()

    def test_queued_immutable_and_late_results(self):
        names=self.renders(2)
        self.mark(names,review_stage="first")
        self.png(names[0])
        self.check().assert_not_called()
        self.mark(self.renders(1,"second"))
        def late(*args):
            self.mark(self.renders(1,"third"))
            return reply(new=[remark()])
        self.check(late)
        self.assertFalse(self.open_remarks())
        self.assertIn("third",self.sent_text(self.check()))

    def test_dispute_is_visible_and_reversible(self):
        import dialog
        self.mark(self.renders(1))
        self.check(Mock(return_value=reply(new=[remark()])))
        rid=self.open_remarks()[0]["id"]
        obj=dict(id=rid,reason="Нет зазора",evidence="Замер на кадре снизу")
        self.mark(critic_disputes=[obj])
        self.assertEqual(len(self.open_remarks()),1)
        self.inbox()
        self.mark(critic_disputes=[obj])
        info=dialog.studio(self.db,dict(id="room"))
        self.assertIn("Замер",info["critic"]["disputes"][0]["reason"])
        self.panel(remark=rid,do="reopen")
        self.assertEqual(len(self.open_remarks()),1)
        self.assertIn("Ножка",str(self.inbox()))

    def test_duplicate_across_disputed(self):
        self.mark(self.renders(1))
        self.check(Mock(return_value=reply(new=[remark("Носовой датчик ПВД слишком длинный на фото")])))
        rid=self.open_remarks()[0]["id"]
        self.inbox()
        self.mark(self.renders(1,"next"),critic_disputes=[dict(id=rid,reason="Проверено",evidence="Сверка по схеме")])
        self.check(Mock(return_value=reply(new=[remark("Длина ПВД непропорционально длинная"),dict(remark("Повтор"),duplicate_of=rid),remark("Стойка слишком короткая")])))
        self.assertEqual([r["text"] for r in self.open_remarks()],["Стойка слишком короткая"])

    def test_render_scoping_and_expiry(self):
        import dialog, render_jobs, os
        self.start("different","b"*32)
        for tag,run in (("a",self.run_id),("b","b"*32)):
            label="job-"+tag*16
            sessions.track_render(self.journal,run,label)
            path=self.root/"exchange"/"renders"/(label+".json")
            path.write_text(json.dumps(dict(id=label,total=1,state="done",files=["renders/"+label+"-01.png"])))
            os.utime(path,(time.time()-30,)*2)
        self.assertEqual(render_jobs.recent(self.root/"exchange",overview=True),[])
        for name,tag in (("room","a"),("different","b")):
            jobs=dialog.studio(self.db,dict(id=name))["renders"]
            self.assertEqual([j["id"] for j in jobs],["job-"+tag*16])

    def test_unknown_is_a_completed_review(self):
        names=self.renders(2)
        self.mark(names,review_stage="final")
        self.check(Mock(return_value=reply("unknown","Нужен вид сбоку")))
        previous=self.rev
        self.mark()
        out=self.journal.dispatch(dict(op="summary",id="room",critic_rev=self.rev))
        self.assertEqual(out["state"],"unknown")
        self.assertTrue(out["review_executed"])
        self.assertEqual(out["reviewed_rev"],previous)
        self.assertEqual(set(out["reviewed_frames"]),set(names))

    def test_short_answer_retry_splits_remaining(self):
        names=self.renders(5)
        self.mark(names)
        send=self.check(Mock(return_value=dict(stop_reason="length",content=[dict(type="text",text='{"views":[')])))
        entry=self.panel()["history"][0]
        self.assertEqual(send.call_count,1)
        self.assertEqual(entry["state"],"error")
        self.panel(check=True,retry=entry["id"])
        def complete(n):
            return dict(stop_reason="max_tokens",content=[dict(type="text",text=json.dumps(dict(
                verdict="pass",views=[dict(frame=i+1,seen="Visible") for i in range(n)],new=[],old=[])))])
        sent=self.check(Mock(side_effect=[complete(2),complete(2),complete(1)]))
        self.assertEqual(sent.call_count,3)
        self.assertEqual(self.panel()["history"][0]["state"],"pass")
        self.assertEqual(len(self.panel()["history"][0]["views"]),5)

    def test_dedup_preserves_location_and_severity(self):
        one=remark("Кнопка покупки перекрыта панелью справа",1)
        two=remark("Кнопка покупки перекрыта панелью слева",2)
        merged=critic.merge_reports([(0,dict(new=[one,dict(one,frame=2,severity="critical"),two]))])
        self.assertEqual(len(merged["new"]),2)
        self.assertEqual(merged["new"][0]["severity"],"critical")

    def test_detail_sheet_checks_current_bytes(self):
        from PIL import Image
        import hashlib
        root=self.root/"exchange"
        p=root/"renders"/"layout.png"
        Image.new("RGB",(1440,900)).save(p)
        frame=dict(name="renders/layout.png",sha=hashlib.sha256(p.read_bytes()).hexdigest())
        self.assertTrue(critic.frames_store.detail_sheet(root,[frame]))
        Image.new("RGB",(1400,900)).save(p)
        self.assertIsNone(critic.frames_store.detail_sheet(root,[frame]))

    def test_short_answer_not_accepted(self):
        for i,reason in enumerate(["length",None]):
            self.mark(self.renders(2,str(i)))
            self.check(Mock(return_value=dict(stop_reason=reason,content=[dict(type="text",text='{"views":[{"frame":1')])))
            h=self.panel()["history"][0]
            self.assertEqual(h["state"],"error")
            self.assertEqual(len(h["retryNames"]),2)
            self.assertIn("лимит" if reason else "оборвался",h["note"])
            self.assertEqual(self.panel()["coverage"]["described"],0)

    def test_keep_stage_context_when_waiting_on_finish(self):
        stage=self.mark(self.renders(2),review_stage="preview")
        self.mark(op="finish")
        self.check()
        self.assertEqual(self.panel()["history"][0]["rev"],stage["rev"])

    def test_cancel_auto_queue(self):
        self.mark(self.renders(3))
        self.prefs(mode="manual")
        self.check().assert_not_called()
        self.assertFalse(self.panel()["status"]["busy"])

    def test_no_double_failure_without_delivery(self):
        self.mark(self.renders(1))
        self.check(Mock(return_value=reply(new=[remark(),remark()])))
        self.assertEqual(len(self.open_remarks()),1)
        rid=self.open_remarks()[0]["id"]
        still=Mock(return_value=reply(old=[dict(id=rid,status="still")]*2))
        self.mark(self.renders(1,"a"))
        self.check(still)
        self.assertEqual(self.open_remarks()[0]["fails"],0)
        self.inbox()
        self.mark(self.renders(1,"b"))
        self.check(still)
        self.assertEqual(self.open_remarks()[0]["fails"],1)

    def test_retry_reuses_review(self):
        request=dict(id="room",op="mark",rev=self.rev,run=self.run_id,update="xyz",
                     data=dict(verified="yes",next="more",review_frames=self.renders(1)))
        first=self.journal.dispatch(request)
        retry=self.journal.dispatch(request)
        self.assertEqual(first["rev"],retry["rev"])
        self.assertEqual(retry["critic"]["state"],"pending")
        self.assertEqual(len(self.panel()["history"]),1)

    def test_subfolder_preview(self):
        self.post_image(self.png("renders/door.png"))
        self.assertEqual(self.panel()["selected"],1)

class Delivery(Base):
    def defect(self, frames=None, op="mark", send=None):
        self.mark(frames or self.renders(1), op=op)
        self.check(send or Mock(return_value=reply("fix", "Ножка не касается пола", new=[remark()])))

    def test_mark_response_and_summary(self):
        self.defect()
        out = self.summary()
        self.assertEqual(out["state"], "fix")
        self.assertEqual(out["summary"], "Ножка не касается пола")
        self.assertEqual(out["remarks"][0]["text"], "Ножка висит")
        self.assertEqual(out["remarks"][0]["frame"], "renders/r00.png")
        self.assertIn("совет", out["advice"])
        self.assertEqual(self.inbox(), [])

    def test_reminder_without_new_frames(self):
        self.defect()
        self.summary()
        out = self.mark()
        self.assertEqual(out["critic"]["state"], "open")
        self.assertEqual(out["critic"]["remarks"][0]["text"], "Ножка висит")

    def test_late_result_arrives_once_in_inbox(self):
        self.defect()
        items = self.inbox()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["kind"], "critic")
        self.assertTrue(items[0]["text"].startswith("Отвечать не нужно"))
        self.assertIn("Ножка висит", items[0]["text"])
        self.assertEqual(self.inbox(), [])

    def test_note_blocks_neither_finish_nor_approve(self):
        import dialog

        self.defect()
        out = self.mark(op="finish")
        self.assertEqual(out["data"]["close_request"], "finish")
        state = dialog.studio(self.db, dict(id="room"))
        self.assertEqual(state["messages"], [])
        self.assertEqual(state["critic"]["open"], 1)
        done = dialog.studio(self.db, dict(id="room", decision="approve", rev=state["rev"]))
        self.assertEqual(done["data"]["state"], "done")

    def test_finish_requests_closure_while_critic_thinks(self):
        out = self.mark(self.renders(1), op="finish")
        self.assertEqual(out["critic"]["state"], "pending")
        self.assertEqual(out["data"]["close_request"], "finish")

    def test_unreleased_not_delivered_anywhere(self):
        self.prefs(mode="auto", auto_send=False)
        self.defect()
        out = self.summary()
        self.assertEqual(out["state"], "held")
        self.assertNotIn("Ножка", json.dumps(out, ensure_ascii=False))
        self.assertNotIn("critic", self.mark())
        self.assertEqual(self.inbox(), [])
        handoff = self.journal.dispatch(dict(id="room", op="handoff"))
        self.assertNotIn("Ножка", json.dumps(handoff["handoff"], ensure_ascii=False))
        self.panel(remark=self.open_remarks()[0]["id"], do="release")
        self.assertIn("Ножка висит", self.inbox()[0]["text"])

    def test_off_delivers_nothing(self):
        self.defect()
        self.prefs(mode="off")
        self.assertNotIn("critic", self.mark())
        self.assertEqual(self.inbox(), [])
        handoff = self.journal.dispatch(dict(id="room", op="handoff"))
        self.assertNotIn("critic", handoff["handoff"]["memory"])
        self.assertEqual(len(self.open_remarks()), 1)

    def test_new_chat_gets_remarks_in_handoff(self):
        self.defect(send=Mock(return_value=reply("fix", "Две проблемы", new=[remark(), remark("Пятно на сиденье")])))
        self.summary()
        ids = [r["id"] for r in self.open_remarks()]
        self.panel(remark=ids[1], do="dismiss")
        self.run_id = "c" * 32
        out = self.journal.dispatch(dict(id="room", op="resume", run=self.run_id))
        memory = out["handoff"]["memory"]["critic"]
        self.assertEqual([r["id"] for r in memory["open"]], [ids[0]])
        self.assertEqual(len(memory["do_not_raise"]), 1)
        self.assertEqual(memory["last"]["verdict"], "fix")
        self.assertEqual(self.inbox(), [])

    def test_fixed_remark_closes_and_model_sees_journal(self):
        self.defect()
        self.summary()
        rid = self.open_remarks()[0]["id"]
        self.mark(self.renders(1, "after"))
        send = self.check(Mock(return_value=reply("pass", "Исправлено", old=[dict(id=rid, status="fixed")])))
        self.assertIn(f"#{rid}", self.sent_text(send))
        self.assertEqual(self.open_remarks(), [])
        self.assertEqual(self.summary()["remarks"], [])

    def test_background_pass_after_mark_reaches_inbox_and_finish(self):
        self.mark(self.renders(1))
        self.check(Mock(return_value=reply("pass","Хорошо")))
        self.assertIn("pass",self.inbox()[0]["text"])
        self.assertEqual(self.inbox(),[])
        final=self.mark(op="finish")
        self.assertEqual(final["critic"]["state"],"pass")
        self.assertNotIn("review_frames",final["data"])
        self.assertFalse(self.panel()["status"]["busy"])

    def test_crash_after_reserve_does_not_resubmit(self):
        self.mark(self.renders(1))
        with self.assertRaises(SystemExit):
            self.check(Mock(side_effect=SystemExit()))
        with connection(self.db) as db:
            row=critic.recover_running(db,float("inf"))[0]
            self.assertGreater(row["cost"],0)
        self.assertIn("не удалась",self.inbox()[0]["text"])
        self.assertEqual(self.inbox(),[])
        self.assertEqual(self.panel()["status"]["new"],0)
        self.assertEqual(self.mark(op="finish")["critic"]["state"],"error")
        self.check().assert_not_called()

    def test_independent_observations_and_job_intents(self):
        import observations
        import output_policy
        base=self.root/"custom"
        base.mkdir()
        output_policy.save(self.root,"custom",str(base))
        project=base/"room"
        project.mkdir()
        path=project/"сцена.blend"
        path.write_bytes(b"blend")
        (base/"private.blend").write_bytes(b"hidden")
        (project/"secret.env").write_text("hidden")
        job="job-123456789abcdef0"
        sessions.track_render(self.journal,self.run_id,job)
        sessions.track_render(self.journal,self.run_id,job)
        first=observations.scan(self.db,self.root,{})
        path.write_bytes(b"changed")
        second=observations.scan(self.db,self.root,first)
        def summary():
            return self.journal.dispatch(dict(op="summary",id="room"))
        self.assertEqual(summary()["recovery"]["files"],[])
        observations.scan(self.db,self.root,second)
        record=summary()["recovery"]
        self.assertEqual([f["path"] for f in record["files"]],[str(path)])
        self.assertEqual(record["render_ids"],[job])
        self.assertEqual(summary()["rev"],self.rev)
        new=self.journal.dispatch(dict(op="resume",id="room",run="b"*32))
        self.assertEqual(new["handoff"]["memory"]["recovery"],record)
        with self.assertRaises(ValueError):
            sessions.track_render(self.journal,self.run_id,job)

    def test_old_client_cli_flow(self):
        local = self.root / "session.json"
        local.write_text(json.dumps(dict(id="room", run=self.run_id, rev=self.rev)))
        frames = self.renders(1)

        def send(q):
            if q.get("critic_rev"):
                self.check(Mock(return_value=reply("fix", "Щель", new=[remark("Щель у двери")])))
            return self.journal.dispatch(q)

        out = io.StringIO()
        payload = dict(verified="v", next="n", review_frames=frames)
        with patch("time.sleep"), redirect_stdout(out), redirect_stderr(io.StringIO()):
            sessions.cli(["finish", "-"], local, send, lambda _: payload)
        response = json.loads(out.getvalue())
        self.assertEqual(response["critic"]["remarks"][0]["text"], "Щель у двери")
        self.assertIn("studio", response)
        self.assertEqual(self.inbox(), [])


if __name__ == "__main__":
    unittest.main()

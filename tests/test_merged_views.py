"""Post-export comparisons must respect individual framings and performance scope."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from scripts.check_merged_delivery import check


class ViewChecks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.review = self.root / "review.json"
        self.text = ("单条 8 秒，竖屏。\n段落A｜柜台\n杯口特写，水纹消失。\n"
                     "店员近景，来电铃响，眼皮一跳，抿住嘴。\n【全局约束】无字幕。")
        self.spec = {"source": "approved.txt", "duration_sec": 8, "segments": [{
            "start": "段落A｜", "views": 2, "required": ["水纹消失", "抿住嘴"],
            "speech": "silent", "risks": [], "view_evidence": [
                {"start": "杯口特写", "no_face": "只见杯子", "required": ["水纹消失"]},
                {"start": "店员近景", "performance": ["来电铃响", "眼皮一跳", "抿住嘴"], "required": ["店员近景"]}]}]}

    def prepare(self):
        data = self.text.encode("utf-8")
        self.spec["source_sha256"] = hashlib.sha256(data).hexdigest()
        self.review.write_text(json.dumps({"p.txt": self.spec}), encoding="utf-8")
        (self.root / "approved.txt").write_bytes(data)
        with ZipFile(self.root / "p.zip", "w") as z:
            z.writestr("p.txt", data)
        (self.root / "p.txt").write_bytes(data)

    def strict(self, suffix="zip"):
        self.prepare()
        return check(self.root / ("p." + suffix), self.review, require_views=True)

    def test_same_result_for_a_single_text_and_a_package(self):
        for suffix in ("zip", "txt"):
            data = self.strict(suffix)
            self.assertEqual(data["status"], "TEXT_MATCH_ONLY", data)
            self.assertEqual(data["views_checked"], 2)
            self.assertFalse(data["media_quality_verified"])
            self.assertFalse(data["generation_authorized"])

    def test_reversed_or_cross_view_performance_cannot_pass(self):
        row = self.spec["segments"][0]["view_evidence"][1]
        for cues in (["眼皮一跳", "来电铃响", "抿住嘴"], ["水纹消失", "眼皮一跳", "抿住嘴"],
                     ["来电铃响", "眼皮一跳", "无字幕"], ["来电铃响"] * 3, []):
            row["performance"] = cues
            with self.subTest(cues=cues):
                self.assertEqual(self.strict()["status"], "BLOCK")

    def test_missing_view_or_mismatched_duration(self):
        self.spec["duration_sec"] = 9
        self.assertEqual(self.strict()["status"], "BLOCK")
        self.spec["duration_sec"] = 8
        self.spec["segments"][0]["view_evidence"].pop()
        self.assertEqual(self.strict()["status"], "BLOCK")
        self.spec["segments"][0].pop("view_evidence")
        self.assertEqual(self.strict()["status"], "BLOCK")

    def test_explicit_switch_cannot_steal_the_other_performers_reaction(self):
        row = self.spec["segments"][0]
        row.update(views=1, required=["铃响"], view_evidence=[
            {"start": "甲近景", "required": ["甲近景"], "performance": ["铃响", "眼皮一跳", "抿住嘴"]}])
        for speech in ("offscreen", "silent", "sync"):
            row["speech"] = speech
            for move in ("取景换到", "画面变为", "下一个画面是", "切换机位", "换成另一个机位"):
                self.text = f"单条 8 秒\n段落A｜柜台\n甲近景。铃响。{move}乙近景，乙眼皮一跳，随后抿住嘴。"
                with self.subTest(speech=speech, move=move):
                    self.assertEqual(self.strict()["status"], "BLOCK")

    def test_transition_belongs_to_the_following_framing(self):
        self.text = self.text.replace("店员近景", "随后取景换到店员近景")
        row = self.spec["segments"][0]
        for marker in ("店员近景", "随后取景换到店员近景"):
            row["view_evidence"][1]["start"] = marker
            self.assertEqual(self.strict()["status"], "TEXT_MATCH_ONLY")
        row["view_evidence"][1]["start"] = "店员近景"
        row["view_evidence"][0]["required"] = ["取景换到"]
        self.assertEqual(self.strict()["status"], "BLOCK")

    def test_short_segment_budget_and_negated_switch(self):
        self.text = self.text.replace("杯口特写，", "杯口特写，不切换机位，")
        self.assertEqual(self.strict()["status"], "TEXT_MATCH_ONLY")
        self.text = self.text.replace("8 秒", "1.5 秒")
        self.spec["duration_sec"] = 1.5
        self.assertEqual(self.strict()["status"], "BLOCK")

    def test_ambiguous_text_names_or_manifest_keys(self):
        self.prepare()
        with ZipFile(self.root / "p.zip", "a") as z:
            z.writestr("P.TXT", self.text)
        self.review.write_text(json.dumps({"p.txt": self.spec, "P.TXT": self.spec}), encoding="utf-8")
        with self.assertRaises(ValueError):
            check(self.root / "p.zip", self.review)
        self.prepare()
        self.review.write_text('{"p.txt":null,"p.txt":' + json.dumps(self.spec) + "}", encoding="utf-8")
        with self.assertRaises(ValueError):
            check(self.root / "p.zip", self.review)

    def test_unlisted_segment_with_alternate_heading(self):
        self.text += "\n  【段落 B】走廊\n换成另一个人"
        self.prepare()
        self.assertEqual(check(self.root / "p.zip", self.review)["status"], "BLOCK")

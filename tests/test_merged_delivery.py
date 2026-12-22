import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_merged_delivery as merged_delivery
from check_merged_delivery import check


class ExportReview(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.text = "段落A｜清晨\n钟响，店员抬头。\n段落B｜窗外\n日光落在桌上。"
        self.rows = [
            dict(start="段落A｜", views=1, required=["钟响", "店员抬头"], speech="silent", risks=[]),
            dict(start="段落B｜", views=1, required=["日光"], speech="silent", risks=[]),
        ]

    def run_check(self, final=None):
        archive = self.root / "export.zip"
        review = self.root / "review.json"
        (self.root / "original").write_bytes(self.text.encode())
        digest = hashlib.sha256(self.text.encode()).hexdigest()
        review.write_text(json.dumps({"p.txt": {"source": "original", "source_sha256": digest, "segments": self.rows}}), encoding="utf-8")
        with ZipFile(archive, "w") as z:
            z.writestr("p.txt", self.text if final is None else final)
        return check(archive, review)["status"]

    def test_control(self):
        self.assertEqual(self.run_check(), "TEXT_MATCH_ONLY")

    def test_after_export_edit(self):
        self.assertEqual(self.run_check(self.text + "加字幕"), "BLOCK")

    def test_mutated_source_and_export(self):
        self.run_check()
        changed = self.text + "加字幕"
        (self.root / "original").write_bytes(changed.encode())
        with ZipFile(self.root / "export.zip", "w") as z:
            z.writestr("p.txt", changed)
        self.assertEqual(check(self.root / "export.zip", self.root / "review.json")["status"], "BLOCK")

    def test_wrong_segment(self):
        self.rows[1]["required"] = ["钟响"]
        self.assertEqual(self.run_check(), "BLOCK")

    def test_hidden_segment(self):
        self.rows.pop()
        self.assertEqual(self.run_check(), "BLOCK")

    def test_dialogue_in_merged_shot(self):
        self.rows[0]["speech"] = "sync"
        self.assertEqual(self.run_check(), "BLOCK")

    def test_missing_speech_policy(self):
        del self.rows[0]["speech"]
        self.assertEqual(self.run_check(), "BLOCK")

    def test_pending_risk(self):
        self.rows[0]["risks"] = ["手部交互未拆分"]
        self.assertEqual(self.run_check(), "BLOCK")

    def test_single_segment_multiple_views(self):
        self.rows.pop()
        self.rows[0]["speech"] = "sync"
        self.text = "段落A｜清晨\n钟响，店员抬头。"
        self.assertEqual(self.run_check(), "TEXT_MATCH_ONLY")
        self.text += "取景换到另一个机位。"
        self.assertEqual(self.run_check(), "BLOCK")

    def test_no_support_bypass(self):
        self.run_check()
        manifest = self.root / "review.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["p.txt"] = "support"
        manifest.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            check(self.root / "export.zip", manifest)

    def test_unreviewed_copy_page(self):
        self.run_check()
        archive = self.root / "export.zip"
        with ZipFile(archive, "a") as z:
            z.writestr("copy.html", "另一份正文")
        with self.assertRaises(ValueError):
            check(archive, self.root / "review.json")

    def test_missing_review(self):
        with self.assertRaises(FileNotFoundError):
            check(self.root / "export.zip", self.root / "absent.json")

    def test_zip_member_size_limit_is_enforced_before_reading(self):
        self.run_check()
        with mock.patch.object(merged_delivery, "MAX_ZIP_MEMBER_BYTES", 4):
            with self.assertRaisesRegex(ValueError, "uncompressed size"):
                check(self.root / "export.zip", self.root / "review.json")

    def test_zip_total_size_limit_is_enforced(self):
        self.run_check()
        with mock.patch.object(merged_delivery, "MAX_ZIP_MEMBER_BYTES", 10_000), mock.patch.object(
                merged_delivery, "MAX_ZIP_TOTAL_BYTES", 4):
            with self.assertRaisesRegex(ValueError, "uncompressed size"):
                check(self.root / "export.zip", self.root / "review.json")

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from scripts.compile_intent_delivery import compile_intent_delivery
from scripts.intent_handoff import IntentHandoffError, intake_readiness, validate_intent_handoff
from tests.review_fixture import mechanical_review

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "samples/papercut_empty_shot_intent.json"


class IntakeGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.capture = self.base / "captures"
        self.capture.mkdir()
        self.task = json.loads(SAMPLE.read_text(encoding="utf-8"))

    def _artifacts_and_review(self, task):
        draft = compile_intent_delivery(task, self.base / "draft", draft=True)
        artifacts = {"prompt_packages": json.dumps(draft["prompts"], ensure_ascii=False, sort_keys=True, separators=(",", ":"))}
        return artifacts, mechanical_review(ROOT, task, artifacts, self.capture)

    def _formal(self, task, name):
        _, review = self._artifacts_and_review(task)
        return compile_intent_delivery(task, self.base / name, review=review, capture_root=self.capture, session_id="mechanical-test-session")

    def test_complete_intake_allows_formal_delivery(self):
        self.assertEqual(intake_readiness(self.task)["status"], "OK")
        out = self._formal(self.task, "formal")
        self.assertEqual(out["delivery"]["intake_check"]["status"], "OK")
        self.assertEqual(out["delivery"]["delivery_readiness"], "REVIEW_EVIDENCE_READY")
        self.assertTrue((self.base / "formal" / "13_Final_Prompt.md").is_file())

    def test_missing_intake_blocks_formal_but_draft_still_compiles(self):
        task = copy.deepcopy(self.task)
        task.pop("intake")
        self.assertEqual(intake_readiness(task)["status"], "MISSING")
        draft = compile_intent_delivery(task, self.base / "draft_missing", draft=True)
        self.assertEqual(draft["delivery"]["intake_check"]["status"], "MISSING")
        out = self._formal(task, "missing")
        self.assertEqual(out["delivery"]["intake_check"]["status"], "MISSING")
        self.assertEqual(out["delivery"]["delivery_readiness"], "DRAFT_REVIEW_REQUIRED")
        self.assertFalse((self.base / "missing" / "13_Final_Prompt.md").exists())

    def test_unresolved_dimension_blocks_formal(self):
        task = copy.deepcopy(self.task)
        task["intake"]["mode"] = "L1"
        task["intake"]["questions_asked"] = 1
        task["intake"]["dimensions"]["story_intent"] = {"state": "unresolved", "value": ""}
        check = intake_readiness(task)
        self.assertEqual(check["status"], "UNRESOLVED")
        self.assertEqual(check["unresolved_dimensions"], ["story_intent"])
        out = self._formal(task, "unresolved")
        self.assertEqual(out["delivery"]["intake_check"]["status"], "UNRESOLVED")
        self.assertEqual(out["delivery"]["delivery_readiness"], "DRAFT_REVIEW_REQUIRED")
        self.assertFalse((self.base / "unresolved" / "13_Final_Prompt.md").exists())

    def test_cli_reports_intake_codes(self):
        cases = (
            ("missing", lambda t: t.pop("intake"), "INTENT_INTAKE_REQUIRED"),
            ("unresolved", lambda t: (t["intake"].__setitem__("mode", "L1"), t["intake"].__setitem__("questions_asked", 1), t["intake"]["dimensions"].__setitem__("ai_authority", {"state": "unresolved", "value": ""})), "INTENT_INTAKE_UNRESOLVED"),
        )
        for label, mutate, code in cases:
            task = copy.deepcopy(self.task)
            mutate(task)
            folder = self.base / ("cli_" + label)
            folder.mkdir()
            task_path = folder / "task.json"
            task_path.write_text(json.dumps(task, ensure_ascii=False), encoding="utf-8")
            _, review = self._artifacts_and_review(task)
            review_path = folder / "review.json"
            review_path.write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-B", str(ROOT / "scripts/compile_intent_delivery.py"), str(task_path), "--out", str(folder / "out"), "--review", str(review_path), "--capture-root", str(self.capture), "--session", "mechanical-test-session"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 1, proc.stderr)
            self.assertIn(code, proc.stderr)
            self.assertFalse((folder / "out" / "13_Final_Prompt.md").exists())

    def test_invalid_intake_records_rejected(self):
        def broken(mutate):
            task = copy.deepcopy(self.task)
            mutate(task["intake"])
            with self.assertRaises(IntentHandoffError):
                validate_intent_handoff(task)
        broken(lambda i: i["dimensions"].pop("story_intent"))
        broken(lambda i: i["dimensions"].__setitem__("extra", {"state": "user_explicit", "value": "x"}))
        broken(lambda i: (i.__setitem__("mode", "L1"), i.__setitem__("questions_asked", 4)))
        broken(lambda i: i["dimensions"]["story_intent"].__setitem__("state", "made_up"))
        broken(lambda i: (i.__setitem__("mode", "L0"), i["dimensions"]["story_intent"].update({"state": "unresolved", "value": ""})))
        broken(lambda i: i["dimensions"]["story_intent"].update({"value": "  "}))
        broken(lambda i: i.__setitem__("user_waived", "yes"))


if __name__ == "__main__":
    unittest.main()

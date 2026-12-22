import json
from pathlib import Path
import sys
import unittest
from subprocess import CompletedProcess
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import blind_test_gate
import lib_doctor
import rule_registry


class StudioGateRegressionTests(unittest.TestCase):
    def test_unrelated_or_ruleless_json_is_rejected(self):
        self.assertTrue(rule_registry.validate({"project": "sample"}))
        self.assertTrue(rule_registry.validate({"schema_version": "rule-registry/v1", "rules": []}))

    def test_doctor_does_not_accept_failed_or_empty_validator_output(self):
        registry = str(ROOT / "docs" / "implementation" / "rule_registry.json")
        for exit_code in (0, 1):
            with self.subTest(exit_code=exit_code), patch.object(
                lib_doctor.subprocess, "run", return_value=CompletedProcess([], exit_code, "", "")
            ):
                issue_count, output = lib_doctor._registry_check(registry)
                self.assertEqual(issue_count, 1)
                self.assertIn("FAIL", output[0])

    def test_blind_audio_threshold_is_registered_as_blocking(self):
        case = [{"group": "A"}]
        spec = {"blind_test": {"train": 1, "holdout": 1, "thresholds": dict(blind_test_gate.DEFAULT_THRESHOLDS)}}
        score = {
            "units": 1, "model_mode": 1, "duration": 1, "sound": 1,
            "audio_exact": 0, "image_exact": 1, "image_mae": 0,
            "unresolved_false_positive": 0, "block_active_assets": 1,
            "block_image_manifest": 1, "block_output_contract": 1, "block_timed_beats": 1,
        }
        report = blind_test_gate.evaluate(spec, case, case, case, score)
        code = "AUDIO_EXACT_BELOW_THRESHOLD"
        self.assertEqual(report["exit_code"], 1)
        self.assertIn(code, [item["code"] for item in report["failures"]])
        registry = json.loads((ROOT / "docs/implementation/rule_registry.json").read_text(encoding="utf-8"))
        self.assertEqual(rule_registry.query(registry, rule_id=code)[0]["severity"], "ERROR")

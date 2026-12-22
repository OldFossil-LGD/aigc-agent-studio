import json
import tempfile
import unittest
from pathlib import Path

from scripts import knowledge_routes, stage_gate


class RequiredEvidenceTests(unittest.TestCase):
    def test_common_discipline(self):
        root = Path(__file__).resolve().parents[1]
        meta = json.loads((root / "references/context-dependencies.json").read_text(encoding="utf-8"))
        for profile in meta["profile_extensions"]:
            with self.subTest(profile=profile):
                plan = knowledge_routes.plan_context(root, profile)
                expected = "NEEDS_DECISION" if profile == "mirror" else "PLAN_ONLY"
                self.assertEqual(plan["status"], expected)
                self.assertIs(plan["generation_authorized"], False)
                self.assertIn("references/workflow-delivery-discipline.md",
                              [row["path"] for row in plan["files"]])

    def test_reference_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "refs").mkdir()
            for rows in (["a"], {"key": "n1"}, [{"effective": True, "node_key": "  "}]):
                with self.subTest(rows=rows):
                    (root / "refs/resolved.json").write_text(json.dumps({"shots": rows}), encoding="utf-8")
                    self.assertEqual(stage_gate.run(temp, "S5.5")[0]["status"], "FAIL")

    def test_manifest_and_waiver_types(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "assets").mkdir()
            for manifest, waiver, expected in [
                ({"ok": True, "counts": {"fail": 0}}, None, "PASS"),
                ({"ok": True}, None, "FAIL"),
                ({"ok": True, "counts": {"fail": False}}, None, "FAIL"),
                ({"ok": "false", "counts": {"fail": 0}}, None, "FAIL"),
                ({"ok": True, "counts": [1]}, None, "FAIL"),
                ([], None, "FAIL"),
                ({}, True, "FAIL"),
                ({}, {"user_quote": True}, "FAIL"),
                ({}, {"user_quote": " "}, "FAIL"),
                ({}, {"user_quote": "测试样例，跳过资产站"}, "WAIVED"),
            ]:
                with self.subTest(manifest=manifest, waiver=waiver):
                    (root / "assets/asset_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
                    (root / "waivers.json").write_text(json.dumps({"S5": waiver}), encoding="utf-8")
                    self.assertEqual(stage_gate.run(temp, "S5")[0]["status"], expected)

import unittest
from pathlib import Path

from scripts.knowledge_routes import check_read_evidence, plan_context


ROOT = Path(__file__).resolve().parents[1]


class ContextRouteRegressionTests(unittest.TestCase):
    def plan(self, features=(), profile="prompt_only", **kwargs):
        result = plan_context(ROOT, profile, features, **kwargs)
        self.assertFalse(result["generation_authorized"])
        self.assertEqual(result["reading_compliance"], "NOT_EVALUATED")
        return result

    def test_breakdown_shot_kinds_have_per_shot_dependencies(self):
        result = self.plan(intent={"shots": [
            {"id": "a", "shot_kind": "character"},
            {"id": "b", "shot_kind": "dialogue"}]})
        self.assertEqual(result["status"], "PLAN_ONLY", result["unresolved"])
        rows = {row["requirement_id"]: row for row in result["coverage"]}
        self.assertIn("references/performance-craft.md", rows["a:shot_kind"]["refs"])
        self.assertIn("references/sound-craft.md", rows["b:shot_kind"]["refs"])
        self.assertIn("performance", rows["b:shot_kind"]["features"])

    def test_style_detail_respects_visual_register_and_explicit_feature(self):
        for register, features, stylized in [
                ("photoreal", [], False), ("stylized", [], True),
                ("illustration", [], True), ("graphic", [], True),
                (None, ["stylized"], True), (None, [], False)]:
            with self.subTest(register=register, features=features):
                intent = {"shots": [{"id": "a", "style_detail": "暖灰低饱和"}]}
                if register:
                    intent["decisions"] = {"visual_style": {
                        "locked": True, "value": {"register": register}}}
                result = self.plan(features, intent=intent)
                self.assertEqual(result["status"], "PLAN_ONLY", result["unresolved"])
                row = next(x for x in result["coverage"] if x["requirement_id"] == "a:style_detail")
                self.assertIn("references/style-library.md", row["refs"])
                self.assertEqual("references/stylized-look-craft.md" in row["refs"], stylized)
                self.assertEqual("stylized" in result["features"], stylized)
                self.assertEqual("stylized_disables_photoreal_defaults" in
                                 result["applicability_rules"], stylized)

    def test_segmented_and_review_routes_are_additive(self):
        for profile, feature, refs in [
                ("prompt_only", "segmented", ["segmented-shot", "segmented-shot-part2",
                                               "block-spec", "sequence-craft"]),
                ("rework", "review", ["review-passes", "post-production", "sound-post-pipeline",
                                      "editing-rhythm", "qa-failure-codes"])]:
            with self.subTest(feature=feature):
                result = self.plan([feature, "performance"], profile)
                self.assertEqual(result["status"], "PLAN_ONLY", result["unresolved"])
                paths = {item["path"] for item in result["files"]}
                for stem in refs + ["performance-craft"]:
                    self.assertIn("references/" + stem + ".md", paths)
                if profile == "rework":
                    self.assertEqual(result["production_support"], "UNSUPPORTED")

    def test_assets_include_standards_and_pipeline_in_shot_coverage(self):
        result = self.plan(intent={"shots": [{"id": "a", "asset_refs": ["person"]}]})
        self.assertEqual(result["status"], "PLAN_ONLY", result["unresolved"])
        row = next(x for x in result["coverage"] if x["requirement_id"] == "a:asset_refs")
        for stem in ("asset-standard", "asset-pipeline", "asset-prompt-spec-part2",
                     "asset-consistency-part2"):
            self.assertIn("references/" + stem + ".md", row["refs"])

    def test_mirror_feature_checks_reverse_declaration_and_rejects_copy_as_original(self):
        spec = {"mode": "copy_reverse", "source_access": "copy_readback", "deliverable": "mirror"}
        for declaration, expected in [(None, "NEEDS_DECISION"), (spec, "PLAN_ONLY"),
                                      (dict(spec, mode="source_replica"), "NEEDS_DECISION")]:
            with self.subTest(declaration=declaration):
                result = self.plan(["mirror", "assets"], reverse_spec=declaration)
                self.assertEqual(result["status"], expected, result["unresolved"])
                self.assertIn("reverse", result["features"])
                self.assertEqual(result["fidelity_permission"], "NOT_EVALUATED")
        self.assertEqual(self.plan(profile=" SOURCE_REPLICA ", reverse_spec=spec)["status"],
                         "NEEDS_DECISION")

    def test_explicit_mirror_cannot_claim_a_production_plan_but_copy_mode_can(self):
        spec = {"mode": "copy_reverse", "source_access": "copy_readback",
                "deliverable": "production_plan"}
        for profile, features in [("mirror", []), ("镜像", []), ("prompt_only", ["mirror"]),
                                  ("copy_reverse", ["mirror"])]:
            with self.subTest(profile=profile):
                result = self.plan(features, profile, reverse_spec=spec)
                self.assertEqual(result["status"], "NEEDS_DECISION", result["unresolved"])
        self.assertEqual(self.plan(profile="copy_reverse", reverse_spec=spec)["status"], "PLAN_ONLY")
        self.assertEqual(self.plan(reverse_spec={})["status"], "NEEDS_DECISION")

    def test_invalid_structures_return_diagnostics_not_tracebacks(self):
        for args in [{"intent": {"shots": [None]}}, {"intent": {"constraints": [None]}},
                     {"intent": {"decisions": ["bad"]}}, {"intent": {"shots": {}}},
                     {"intent": {"sound": False}}, {"intent": {"shots": [{"sound": []}]}},
                     {"intent": {"shots": [{"shot_kind": []}]}},
                     {"intent": {"decisions": {"shot_kind": {"value": []}}}},
                     {"features": None}, {"extra_refs": None}, {"features": {"assets": False}},
                     {"features": ["mirror"], "reverse_spec": ["bad"]}]:
            with self.subTest(args=args):
                result = self.plan(**args)
                self.assertEqual(result["status"], "INVALID_CONTEXT_PLAN")
                self.assertTrue(result["unresolved"])

    def test_legacy_kind_alias_still_routes_with_empty_shot_kind(self):
        result = self.plan(intent={"shots": [{"shot_kind": "", "kind": "empty", "sound": None}]})
        self.assertEqual(result["status"], "PLAN_ONLY")
        self.assertIn("empty", result["features"])

    def test_extra_refs_are_checked_even_when_given_as_an_iterator(self):
        result = self.plan(extra_refs=iter(["../outside.md"]))
        self.assertEqual(result["status"], "INVALID_CONTEXT_PLAN")
        ref = "references/segmented-shot.md"
        result = self.plan(extra_refs=iter([ref]))
        self.assertEqual(result["status"], "PLAN_ONLY")
        self.assertIn(ref, [item["path"] for item in result["files"]])

    def test_unknown_style_register_requires_a_decision(self):
        result = self.plan(intent={"decisions": {"visual_style": {"value": {"register": "typo"}}}})
        self.assertEqual(result["status"], "NEEDS_DECISION")

    def test_malformed_evidence_requires_replanning_or_reading(self):
        for plan in ([], {"request": ["bad"]}, {"request": {"features": None}}):
            with self.subTest(plan=plan):
                result = check_read_evidence(ROOT, plan, {}, ROOT, "session")
                self.assertEqual(result["status"], "REPLAN_REQUIRED")
        receipt = {"session_id": "session", "reads": [{"path": []}]}
        result = check_read_evidence(ROOT, self.plan(), receipt, ROOT, "session")
        self.assertEqual(result["status"], "READS_REQUIRED")

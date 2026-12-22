"""Ensure studio craft additions are selectable and reviewable by their domains."""
import json
import unittest
from pathlib import Path

from scripts.delivery_review import FEATURE_DOMAINS
from scripts.knowledge_catalog import build_catalog
from scripts.knowledge_routes import plan_context


ROOT = Path(__file__).resolve().parents[1]


class StudioRouteRegressionTests(unittest.TestCase):
    def plan(self, profile="prompt_only", features=(), intent=None):
        plan = plan_context(ROOT, profile, features, intent=intent)
        self.assertEqual(plan["status"], "PLAN_ONLY", plan["unresolved"])
        self.assertFalse(plan["generation_authorized"])
        self.assertIn("references/workflow-delivery-discipline.md",
                      {item["path"] for item in plan["files"]})
        return plan

    def test_opening_is_available_for_new_work_and_optional_for_revision(self):
        for profile, features, expected in (
                ("full_film", [], True), ("prompt_only", ["opening"], True),
                ("rework", ["review"], False), ("single_shot", [], False)):
            with self.subTest(profile=profile, features=features):
                paths = {item["path"] for item in self.plan(profile, features)["files"]}
                self.assertEqual("references/opening-confirm.md" in paths, expected)
                if expected:
                    self.assertIn("references/timing-and-segmentation.md", paths)

    def test_action_constraints_do_not_imply_combat(self):
        sample = ROOT / "samples/woodcut_station_creator_intent.json"
        static = json.loads(sample.read_text(encoding="utf-8"))
        everyday = {"constraints": [{"kind": "action", "id": "turn", "text": "他回头。"}]}
        for intent in (static, everyday):
            plan = self.plan(intent=intent)
            self.assertIn("motion", plan["features"])
            self.assertNotIn("fight", plan["features"])
            self.assertFalse(any(row["path"].startswith("references/fight-")
                                 for row in plan["files"]))

    def test_explicit_fight_keeps_generic_motion_and_constraint_evidence(self):
        intent = {"constraints": [{"kind": "action", "id": "fight_scene"}]}
        plan = self.plan(features=["fight"], intent=intent)
        row = plan["coverage"][0]
        self.assertEqual(set(row["features"]), {"motion", "fight"})
        self.assertIn("references/fight-craft.md", row["refs"])
        self.assertIn("references/physical-feedback.md", row["refs"])

    def test_segmented_delivery_includes_splice_requirements(self):
        plan = self.plan(features=["segmented"])
        paths = {item["path"] for item in plan["files"]}
        self.assertIn("references/generation-and-splice.md", paths)
        self.assertIn("references/coverage-and-staging.md", paths)

    def test_new_features_bind_to_reviewable_sources(self):
        entries = build_catalog(ROOT)["entries"]
        self.assertEqual(entries["references/emotion-translation.md"]["domains"], ["performance"])
        for feature, domain, source in (
                ("opening", "story_direction", "opening-confirm"),
                ("timing", "editing_delivery", "timing-and-segmentation"),
                ("fight", "motion_physics", "fight-craft"),
                ("direction", "story_direction", "director-design-basis"),
                ("assets", "assets", "reference-slots"),
                ("assets", "assets", "master-skeleton-and-receipts")):
            with self.subTest(feature=feature, source=source):
                self.assertEqual(FEATURE_DOMAINS.get(feature), domain)
                self.assertIn(domain, entries["references/" + source + ".md"]["domains"])

"""Catalog drift and repeated Schema validation must fail visibly and consistently."""
import json
import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import jsonschema

from scripts import knowledge_catalog as catalog
from scripts import production_schema_validation as sv


class ReferenceClaims(unittest.TestCase):
    def test_strict_references_distinguish_live_counts_from_card_ids_and_row_ranges(self):
        from scripts.audit_prompt import cmd_claims_refs
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "references"
            root.mkdir()
            (root / "a.md").write_text("first\nsecond", encoding="utf-8")
            (root / "b.md").write_text("one", encoding="utf-8")
            index = root / "index.md"
            with contextlib.redirect_stdout(io.StringIO()):
                index.write_text("a.md 2 行，b.md 1 行\nb.md B48 行\na.md 数据表 30–40 行\n", encoding="utf-8")
                self.assertEqual(cmd_claims_refs(tmp, strict=True), 0)
                index.write_text("a.md 2 行，b.md 2 行\n", encoding="utf-8")
                self.assertEqual(cmd_claims_refs(tmp, strict=True), 1)
                self.assertEqual(cmd_claims_refs(tmp, strict=False), 0)


class CatalogIntegrity(unittest.TestCase):
    def test_multimodal_review_is_discoverable_in_each_relevant_domain(self):
        entries = catalog.build_catalog(Path(__file__).resolve().parents[1])["entries"]
        for filename, domains in {
            "references/review-passes.md": {"editing_delivery", "continuity", "performance", "sound"},
            "references/segmented-shot.md": {"camera_space", "editing_delivery"},
            "scripts/media_qc.py": {"editing_delivery", "implementation_publication"},
            "scripts/film_qc_gate.py": {"editing_delivery", "implementation_publication"},
        }.items():
            self.assertLessEqual(domains, set(entries[filename]["domains"]), filename)

    def test_catalog_metadata_cannot_omit_or_reclassify_a_domain(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "references").mkdir()
            (root / "SKILL.md").write_text("# Camera\n", encoding="utf-8")
            path = root / catalog.CATALOG
            for mutation in ("domain", "role", "set", "title", "row", "top"):
                with self.subTest(mutation=mutation):
                    data = catalog.build_catalog(root)
                    row = data["entries"]["SKILL.md"]
                    if mutation == "domain":
                        row["domains"] = ["sound"]
                    elif mutation == "role":
                        row["role"] = "sample"
                    elif mutation == "set":
                        data["domains"].pop("performance")
                    elif mutation == "title":
                        row["headings"] = ["invented"]
                    elif mutation == "row":
                        data["entries"]["SKILL.md"] = None
                    elif mutation == "top":
                        data = []
                    path.write_text(json.dumps(data), encoding="utf-8")
                    before = path.read_bytes()
                    checked = catalog.validate_catalog(root)
                    self.assertEqual(checked["status"], "INVALID_CATALOG")
                    self.assertTrue(checked["errors"])
                    self.assertEqual(path.read_bytes(), before)


class RecordDeterminism(unittest.TestCase):
    def test_graph_bytes_are_stable_across_processes_including_rework(self):
        code = """
from scripts.production_records import initialize_records, apply_rework
import json
def plan(label):
    return {"nodes":[{"id":sid, "role":"prompt", "text":label} for sid in ["B","C","A"]], "edges":[]}
old = initialize_records(plan("first"), [])
new = apply_rework(old, plan("updated"), [])
print(json.dumps([old, new]))
"""
        results = [subprocess.check_output([sys.executable, "-B", "-c", code],
                       cwd=Path(__file__).resolve().parents[1],
                       env=dict(os.environ, PYTHONHASHSEED=str(seed), PYTHONIOENCODING="utf-8"))
                   for seed in (1, 2, 3)]
        self.assertEqual(len(set(results)), 1)


class SchemaReuse(unittest.TestCase):
    def test_reuse_only_the_same_schema_and_validate_every_instance(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sv, "_SCHEMA_DIR", Path(tmp)):
            path = Path(tmp) / "prompt_package.schema.json"
            path.write_text('{"type":"integer","minimum":3}', encoding="utf-8")
            original = jsonschema.validators.validator_for
            with patch.object(jsonschema.validators, "validator_for", wraps=original) as choose:
                sv.validate_prompt_package(3)
                first = choose.call_count
                sv.validate_prompt_package(4)
                self.assertEqual(choose.call_count, first)
                with self.assertRaises(jsonschema.ValidationError):
                    sv.validate_prompt_package(2)
                path.write_text('{"type":"integer","minimum":5}', encoding="utf-8")
                with self.assertRaises(jsonschema.ValidationError):
                    sv.validate_prompt_package(4)
                self.assertGreater(choose.call_count, first)
                path.write_text('{"type":"invented"}', encoding="utf-8")
                with self.assertRaises(jsonschema.SchemaError):
                    sv.validate_prompt_package(8)

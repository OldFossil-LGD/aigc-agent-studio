"""Regression checks for the actual copyable document and its CLI inputs."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from scripts.canonical_prompt import render_many
from scripts.compile_intent_delivery import build_copyable_markdown, compile_intent_delivery
from scripts.verify_delivery_semantics import verify_delivery
from tests.test_world_state_chain import entry, intent as state_intent


FIXTURE = Path(__file__).resolve().parent / "fixtures" / "control_matrix"
CLI = FIXTURE.parents[2] / "scripts" / "verify_delivery_semantics.py"


class DeliveryTextIntegrity(unittest.TestCase):
    def setUp(self):
        self.intent = {"constraints": [{
            "id": "c_camera", "kind": "camera", "text": "固定俯拍",
            "shots": ["shot_01"], "semantics": {"required_any": ["俯拍"], "forbidden": ["平视"]},
        }]}
        self.node = "shot_01__video_candidate_A"
        self.package = {
            "node_id": self.node, "shot_id": "shot_01", "role": "video_candidate",
            "prompt_format": "prompt-package/v1", "blocks": {"visual": "相机固定俯拍。"},
        }

    def test_canonical_node_set_and_bodies(self):
        packages = [self.package, dict(self.package, node_id=self.node + "A")]
        for reviewed in (False, True):
            md = build_copyable_markdown(packages, reviewed=reviewed)
            self.assertEqual(verify_delivery(self.intent, packages, None, md)["status"], "PASS")
            first, last = md.rsplit("\n## ", 1)
            for label, changed, code in (
                ("omit", first, "DELIVERY_TEXT_NODE_MISSING"),
                ("all omitted", first.split("## ")[0] + "俯拍", "DELIVERY_TEXT_NODE_MISSING"),
                ("repeat", md + "\n## " + last, "DELIVERY_TEXT_NODE_DUPLICATED"),
                ("extra", md + "\n## ghost\n俯拍", "DELIVERY_TEXT_NODE_UNKNOWN"),
                ("empty", first + "\n## " + self.node + "A\n  ", "DELIVERY_TEXT_NODE_EMPTY"),
                ("relabel", md.replace(self.node + "A", self.node + "AB"), "DELIVERY_TEXT_NODE_UNKNOWN"),
            ):
                with self.subTest(reviewed=reviewed, label=label):
                    result = verify_delivery(self.intent, packages, None, changed)
                    self.assertIn(code, {item["code"] for item in result["failures"]})
                    self.assertEqual(result["status"], "FAIL")

    def test_legacy_surfaces_and_semantics(self):
        for md in (None, "正上方俯视，固定机位。", "## shot_01\n固定俯拍。",
                   "## `%s`\n固定俯拍。" % self.node):
            with self.subTest(md=md):
                result = verify_delivery(self.intent, [self.package], None, md)
                self.assertEqual(result["status"], "PASS", result["failures"])
        md = "## %s\n平视。\n## ghost\n俯拍。" % self.node
        result = verify_delivery(self.intent, [self.package], None, md)
        codes = {item["code"] for item in result["failures"]}
        self.assertIn("DELIVERY_TEXT_CONSTRAINT_VIOLATED", codes)
        self.assertIn("DELIVERY_TEXT_NODE_UNKNOWN", codes)

    def test_state_and_control_blocks_in_both_views(self):
        raw = state_intent()
        raw["world_state_initial"]["门铃"] = entry("dialogue", "静音")
        for shot in raw["shots"]:
            shot["world_state_refs"].append("门铃")
            shot["world_state_delta"]["门铃"] = "unchanged"
        matrix = json.loads((FIXTURE / "control_matrix_intent.json").read_text(encoding="utf-8"))
        for canonical in (False, True):
            for task in (raw, matrix):
                with self.subTest(canonical=canonical, task=task["goal"]), tempfile.TemporaryDirectory() as tmp:
                    compiled = compile_intent_delivery(task, Path(tmp), draft=True, canonical_13=canonical)
                    doc = Path(compiled["copyable_markdown"]).read_text(encoding="utf-8")
                    self.assertEqual(compiled["verification"]["status"], "PASS", compiled["verification"]["failures"])
                    if task is raw:
                        state = "开场声音/对白状态：门铃：静音。"
                        where = "【附 · continuity】" if canonical else "【continuity】"
                        changes = [(doc.replace(state, "", 1).replace(where, where + "\n" + state, 1),
                                    "WORLD_STATE_CONSUMPTION_MISSING")]
                    else:
                        sound = task["shots"][1]["sound_craft"]
                        changes = [(doc.replace("生成 8 秒", "生成 4 秒", 1), "DECISION_DURATION_CONTRADICTED"),
                                   (doc.replace("裁切 1–5 秒", "裁切 1–7 秒", 1), "DECISION_DURATION_CONTRADICTED"),
                                   (doc.replace(sound, "").replace("机械夹离开开关", sound + "机械夹离开开关"),
                                    "CRAFT_CONSUMPTION_MISSING")]
                        changes.extend([
                            (doc.replace("（生成 8 秒，裁切 1–5 秒）", "", 1), "DELIVERY_TEXT_BLOCK_INVALID"),
                            (doc.replace("画幅 16:9（横屏）；时长 4 秒。", "无", 1), "DELIVERY_TEXT_BLOCK_INVALID"),
                        ])
                    for changed, code in changes:
                        with self.subTest(code=code):
                            self.assertNotEqual(doc, changed)
                            check = verify_delivery(task, compiled["prompts"], compiled["graph"], changed)
                            self.assertIn(code, {f["code"] for f in check["failures"]})

    def test_only_the_actual_block_body_can_supply_evidence(self):
        p = dict(self.package, blocks={"visual": "固定俯拍。", "sound": "雨声。"})
        for render in (build_copyable_markdown, render_many):
            doc = render([p])
            self.assertEqual(verify_delivery(self.intent, [p], None, doc)["status"], "PASS")
            for bad in (doc.replace("雨声。", ""), doc + "\n### ghost\n",
                        doc + "\n【附 · ghost】\n雨声。", doc.replace(self.node, self.node + " ghost"),
                        doc.replace("固定俯拍。", "固定机位。").replace("雨声。", "雨声。俯拍。"),
                        doc.replace("【11 · 声音】", "【10 · 声音】") if render is render_many else "## ghost\n俯拍。"):
                with self.subTest(renderer=render.__name__, bad=bad):
                    self.assertEqual(verify_delivery(self.intent, [p], None, bad)["status"], "FAIL")
        for required in ("11", "声音", "站 6", "覆盖率"):
            pkg = dict(self.package, blocks={"visual": required})
            task = {"constraints": [dict(self.intent["constraints"][0], semantics={"required_any": [required]})]}
            doc = render_many([pkg]).replace("\n" + required + "\n", "\n固定机位。\n")
            self.assertEqual(verify_delivery(task, [pkg], None, doc)["status"], "FAIL", required)

    def test_missing_or_unidentifiable_sections_do_not_share_evidence(self):
        packages = [self.package, dict(self.package, shot_id="shot_02", node_id="shot_02__video_candidate_A")]
        for doc in ("俯拍。", "## shot_01\n俯拍。", "## ghost\n俯拍。", "# 俯拍。"):
            with self.subTest(doc=doc):
                self.assertEqual(verify_delivery(self.intent, packages, None, doc)["status"], "FAIL")
        intent = dict(self.intent, task_type="prompt_only", shots=[{"id": p["shot_id"]} for p in packages])
        only_first = packages[:1]
        check = verify_delivery(intent, only_first, None, render_many(only_first))
        self.assertIn("CANDIDATE_PACKAGE_MISSING", {f["code"] for f in check["failures"]})
        stills = [dict(p, role="candidate_image", node_id=p["node_id"].replace("video_candidate", "candidate_image"))
                  for p in packages]
        mixed = only_first + stills
        self.assertEqual(verify_delivery(intent, mixed, None, render_many(mixed))["status"], "FAIL")
        self.assertEqual(verify_delivery(intent, stills, None, render_many(stills))["status"], "PASS")

    def test_heading_or_wrong_package_block_cannot_replace_required_body(self):
        misplaced = dict(self.package, blocks={"visual": "固定机位。", "sound": "俯拍。"})
        self.assertEqual(verify_delivery(self.intent, [misplaced])["status"], "FAIL")
        doc = "固定机位。\n### 俯拍。"
        self.assertEqual(verify_delivery(self.intent, [self.package], None, doc)["status"], "FAIL")

    def test_block_numbers_and_node_ids_do_not_count_as_a_duration(self):
        intent = dict(self.intent, duration_sec=1)
        result = verify_delivery(intent, [self.package], None, render_many([self.package]))
        self.assertIn("DECISION_DURATION_NOT_DELIVERED", {f["code"] for f in result["failures"]})

    def test_generated_reference_list_and_creative_text_can_share_a_line(self):
        pkg = dict(self.package, blocks={"visual": '固定俯拍。 引用： {{Node "source"}}'})
        result = verify_delivery(self.intent, [pkg], None, build_copyable_markdown([pkg]))
        self.assertEqual(result["status"], "PASS", result["failures"])

    def test_report_never_writes_to_an_input_even_on_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            shutil.copytree(FIXTURE / "control_matrix_positive", folder, dirs_exist_ok=True)
            intent = folder / "input.json"
            shutil.copyfile(FIXTURE / "control_matrix_intent.json", intent)
            source = folder / "13_Final_Prompt.md"
            alias = folder / "alias.md"
            alias.hardlink_to(source)
            for path in (intent, source, folder / "04_prompt_packages.jsonl", folder / "03_shot_graph_plan.json",
                         alias, folder / "missing", folder):
                with self.subTest(path=path):
                    before = path.read_bytes() if path.is_file() else None
                    extra = ["--markdown", str(path)] if not path.exists() else []
                    run = subprocess.run([sys.executable, "-B", "-X", "utf8", str(CLI), "--intent", str(intent),
                                          "--out", str(folder), "--report", str(path), *extra],
                                         capture_output=True, encoding="utf-8")
                    self.assertEqual(path.read_bytes() if path.is_file() else None, before)
                    self.assertEqual(run.returncode, 2, run.stderr)
                    self.assertEqual(json.loads(run.stdout)["status"], "FAIL")

    def test_cli_must_read_requested_files_and_replace_stale_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            shutil.copytree(FIXTURE / "control_matrix_positive", folder, dirs_exist_ok=True)
            report = folder / "report.json"
            command = [sys.executable, "-B", "-X", "utf8", str(CLI),
                       "--intent", str(FIXTURE / "control_matrix_intent.json"),
                       "--out", str(folder), "--report", str(report)]

            def check(expected, *args):
                run = subprocess.run([*command, *args], capture_output=True, encoding="utf-8")
                self.assertEqual(run.returncode, expected, run.stderr)
                data = json.loads(run.stdout)
                self.assertEqual(data["status"], "FAIL" if expected else "PASS")
                saved = json.loads(report.read_text(encoding="utf-8"))
                self.assertEqual(saved["status"], data["status"])
                self.assertEqual(saved["failures"], data["failures"])

            check(0)
            for option in ("--markdown", "--graph", "--packages"):
                with self.subTest(option=option):
                    check(2, option, str(folder / "missing"))
            draft = folder / "13_Draft_Prompt.md"
            (folder / "13_Final_Prompt.md").rename(draft)
            check(2)
            check(0, "--markdown", str(draft))
            graph = folder / "03_shot_graph_plan.json"
            graph.unlink()
            check(2, "--markdown", str(draft))
            for bad in ("{}", '{"nodes":[]}', '{"nodes":[{}]}', "not-json"):
                graph.write_text(bad, encoding="utf-8")
                check(2, "--markdown", str(draft))

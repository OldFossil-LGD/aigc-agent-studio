"""Tests across compiled plans, the IR, its view and the one-command entry."""
import contextlib
import copy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from scripts import production_ir as ir, prompt_ast, studio_run
from scripts.compile_production import compile_production
from scripts.intent_handoff import to_compiler_input

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


class ExistingPlanTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.plan, self.out = Path(temp.name) / "source", Path(temp.name) / "out"
        self.intent = read(ROOT / "samples/papercut_empty_shot_intent.json")
        compile_production(to_compiler_input(self.intent), self.plan)

    def run_plan(self):
        with contextlib.redirect_stdout(io.StringIO()):
            code = studio_run.run(artifacts=str(self.plan), out=str(self.out))
        return code, read(self.out / "00_run_report.json")

    def test_prebuilt_plan_and_actual_status(self):
        self.assertFalse((self.plan / "11_compiler_input.json").exists())
        code, report = self.run_plan()
        self.assertEqual(code, 0, report)
        self.assertEqual(report["status"], "WARN")
        self.assertFalse(any(row["script"] == "compile_production.py" for row in report["steps"]))
        self.assertTrue((self.out / "19_graph_ir.json").is_file())
        evidence = read(self.out / "17_validation_report.json")
        self.assertEqual(evidence["status"], "WARN")
        self.assertIn("EQUIPMENT_UNRESOLVED", {row["rule_id"] for row in evidence["issues"]})
        projected = read(self.out / "16_production_ir.json")
        self.assertEqual(projected["origin"]["artifacts_sha256"]["prompts"],
                         hashlib.sha256((self.plan / "04_prompt_packages.jsonl").read_bytes()).hexdigest())
        self.assertIn("17_validation_report.json", report["artifacts"])

    def test_stage_one_and_planning_views_cannot_overwrite_each_other(self):
        from scripts.compile_intent_delivery import compile_intent_delivery
        compile_intent_delivery(self.intent, self.plan, draft=True)
        view = self.plan / "15_Canonical_Prompt.md"
        previous = view.read_bytes()
        with contextlib.redirect_stdout(io.StringIO()):
            code = studio_run.run(artifacts=str(self.plan), out=str(self.plan))
        self.assertEqual(code, 1)
        self.assertEqual(view.read_bytes(), previous)
        self.assertEqual(self.run_plan()[0], 0)
        other_view = self.out / view.name
        other_bytes = other_view.read_bytes()
        with self.assertRaisesRegex(RuntimeError, "output directory"):
            compile_intent_delivery(self.intent, self.out, draft=True)
        self.assertEqual(other_view.read_bytes(), other_bytes)

    def test_coverage_uses_the_sibling_ir_and_rejects_an_empty_or_stale_ast(self):
        self.out.mkdir()
        source = ir.build(str(self.plan))
        (self.out / "16_production_ir.json").write_text(json.dumps(source), encoding="utf-8")
        path = self.out / "18_prompt_ast.json"
        value = prompt_ast.build(source)
        stale = copy.deepcopy(value)
        stale["shots"][0]["delivery"]["aspect_ratio"] = "16:9"
        for body, code in ((value, 0), (stale, 1), ({}, 1), ({"shots": []}, 1)):
            path.write_text(json.dumps(body), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(prompt_ast.main(["coverage", "--ast", str(path)]), code)
            self.assertEqual(json.loads(output.getvalue())["source_verified"], code == 0)
        self.assertTrue(prompt_ast.validate({}))

    def test_locked_constraints_survive_without_reentering_intent(self):
        document = ir.build(str(self.plan))
        self.assertEqual(len(document["requirements"]), len(self.intent["decisions"]) + len(self.intent["constraints"]))
        self.assertTrue(document["project"]["delivery"]["aspect_ratio"]["locked"])
        view = ir.render(document)
        for req in self.intent["constraints"]:
            self.assertIn(req["text"], view)
        ast = prompt_ast.build(document)
        self.assertFalse([e for e in prompt_ast.validate(ast) if e["severity"] == "ERROR"])
        self.assertEqual({row["requirement_id"] for row in ast["shots"][0]["constraint_coverage"]["covered"]},
                         {row["requirement_id"] for row in document["requirements"] if row["locked"]})
        self.assertNotIn("【10 · 摄影机】\n未给", view)

    def test_invalid_plan_does_not_use_sibling_input_or_old_view(self):
        self.out.mkdir()
        (self.out / "15_Canonical_Prompt.md").write_text("old", encoding="utf-8")
        (self.plan / "11_compiler_input.json").write_text(json.dumps(to_compiler_input(self.intent)), encoding="utf-8")
        package = self.plan / "04_prompt_packages.jsonl"
        original = package.read_text(encoding="utf-8")
        for mutation in (None, original.replace("雨声", "汽笛"), ""):
            with self.subTest(mutation=bool(mutation)):
                if mutation is None:
                    package.unlink()
                else:
                    package.write_text(mutation, encoding="utf-8")
                code, report = self.run_plan()
                self.assertEqual(code, 1)
                self.assertEqual(report["status"], "BLOCK")
                self.assertNotIn("15_Canonical_Prompt.md", report["artifacts"])
                self.assertIn("04", report["blocked_at"])

    def test_locked_intent_cannot_be_overridden_during_migration(self):
        changed = copy.deepcopy(self.intent)
        changed["decisions"]["aspect_ratio"]["value"] = "16:9"
        with self.assertRaisesRegex(ValueError, "aspect_ratio"):
            ir.build(str(self.plan), changed)

    def test_decision_log_cannot_override_real_contract_values(self):
        path = self.plan / "01_production_contract.json"
        source = read(path)
        for field, key, value in (("aspect_ratio", None, "16:9"), ("visual_style", "text", "黑白木刻"),
                                  ("visual_style", "register", "photoreal"), ("duration_sec", None, 9)):
            with self.subTest(field=field, key=key):
                changed = copy.deepcopy(source)
                row = next(row for row in changed["production_contract"]["decision_log"] if row["field"] == field)
                if key:
                    row["value"][key] = value
                else:
                    row["value"] = value
                path.write_text(json.dumps(changed), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, field):
                    ir.build(str(self.plan))
        code, result = self.run_plan()
        self.assertEqual((code, result["status"]), (1, "BLOCK"))
        self.assertNotIn("15_Canonical_Prompt.md", result["artifacts"])

    def test_shot_cannot_silently_override_project_or_ast(self):
        doc = ir.build(str(self.plan))
        shot = doc["shots"][0]
        shot["delivery"]["aspect_ratio"] = "16:9"
        self.assertIn("REQ_LOCK_OVERRIDDEN", {i["rule_id"] for i in ir.validate(doc)})
        self.assertTrue(prompt_ast.build(doc)["shots"][0]["constraint_coverage"]["unconsumed_locked_constraints"])
        path = self.plan / "input.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = ir.main(["render", "--ir", str(path), "--out", str(self.plan / "view.md")])
        self.assertEqual(code, 1)
        self.assertFalse((self.plan / "view.md").exists())

    def test_empty_shot_and_sound_restrictions_include_craft(self):
        self.intent["shots"][0].update(performance="一个女人出现在画面中央，她抬手擦眼泪。",
                                       sound_craft="响起配乐，随后有旁白。")
        compile_production(to_compiler_input(self.intent), self.plan)
        doc = ir.build(str(self.plan))
        self.assertTrue({"SHOT_PRESENCE_CONFLICT", "AUDIO_POLICY_VIOLATION"} <=
                        {i["rule_id"] for i in ir.validate(doc)})
        doc["shots"][0]["craft"] = dict(performance="画面不出现人物。", sound_craft="无配乐，无旁白。")
        self.assertFalse([i for i in ir.validate(doc) if i["severity"] == "BLOCK"])

    def test_three_clocks_survive_compilation_and_bad_trim_is_blocked(self):
        data = read(ROOT / "tests/fixtures/control_matrix/control_matrix_intent.json")
        compile_production(to_compiler_input(data), self.plan)
        doc = ir.build(str(self.plan))
        delivery = doc["shots"][0]["delivery"]
        self.assertEqual(delivery["generation_duration_sec"], 8)
        self.assertEqual(delivery["cut_range"], {"start_sec": 1, "end_sec": 5})
        self.assertEqual(prompt_ast.build(doc)["shots"][0]["delivery"], delivery)
        first = ir.render_shot(doc["shots"][0], doc)
        for text in ("成片时长 4s", "生成时长 8s", "素材裁切 1–5s"):
            self.assertIn(text, first)
        self.assertFalse([i for i in ir.validate(doc) if i["severity"] == "BLOCK"])
        delivery["cut_range"]["end_sec"] = 6
        self.assertIn("SHOT_DURATION_INVALID", {i["rule_id"] for i in ir.validate(doc)})
        graph = self.plan / "03_shot_graph_plan.json"
        changed = read(graph)
        changed["shots"][0].pop("shot_timing")
        graph.write_text(json.dumps(changed), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "SHOT_DURATION_INVALID"):
            ir.build(str(self.plan))

    def test_cli_cannot_overwrite_inputs_or_use_one_file_for_two_outputs(self):
        path = self.plan / "01_production_contract.json"
        before = path.read_bytes()
        target = str(self.plan / "result.json")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            for flags in (["--out", str(path)], ["--report", str(path)],
                          ["--out", target, "--report", target]):
                with self.subTest(flags=flags):
                    self.assertEqual(ir.main(["build", "--artifacts", str(self.plan), *flags]), 2)
                    self.assertEqual(path.read_bytes(), before)
                    self.assertFalse(Path(target).exists())

    def test_render_and_ast_cannot_overwrite_their_source(self):
        path = self.plan / "16.json"
        path.write_text(json.dumps(ir.build(str(self.plan))), encoding="utf-8")
        before = path.read_bytes()
        for entry, cmd in ((ir, "render"), (prompt_ast, "build")):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(entry.main([cmd, "--ir", str(path), "--out", str(path)]), 2)
            self.assertEqual(path.read_bytes(), before)

    def test_same_shot_craft_reaches_ir_view_and_ast_without_adding_notes(self):
        craft = dict(performance="听到报时，目光停住。", sound_craft="雪地传来脚步声。",
                     style_detail="纸面暗部呈淡蓝色。", action_feedback="纸屑飘落。",
                     continuity_state="纸钟仍停在正午。", transition="从纸边接入。",
                     motion_path="阴影由左向右移动。", style_notes="保留纸张的棉絮纤维。")
        self.intent["shots"][0].update(craft, notes="PRIVATE_NOTES")
        compile_production(to_compiler_input(self.intent), self.plan)
        document = ir.build(str(self.plan))
        view = ir.render(document)
        ast = json.dumps(prompt_ast.build(document), ensure_ascii=False)
        for field, text in craft.items():
            with self.subTest(field=field):
                self.assertIn(text, view)
                self.assertIn(text, ast)
        self.assertNotIn("PRIVATE_NOTES", view + ast)

    def test_project_and_shot_settings_are_checked_at_the_correct_scope(self):
        self.intent["decisions"]["shot_count"]["value"] = 2
        first = self.intent["shots"][0]
        first["duration_sec"] = 2
        self.intent["shots"].append(dict(first, id="shot_02", duration_sec=3))
        common = dict(kind="duration", source="user_explicit", locked=True, delivery="settings")
        self.intent["constraints"] = [dict(common, id="total", text="5s"),
                                      dict(common, id="local", shots=["shot_02"], text="3 秒")]
        compile_production(to_compiler_input(self.intent), self.plan)
        document = ir.build(str(self.plan))
        shots = prompt_ast.build(document)["shots"]
        self.assertTrue(all(not s["constraint_coverage"]["unconsumed_locked_constraints"] for s in shots))
        self.assertNotIn("5s", ir.render_shot(document["shots"][0], document))
        self.intent["constraints"][1]["text"] = "5s"
        compile_production(to_compiler_input(self.intent), self.plan)
        wrong = ir.build(str(self.plan))
        self.assertIn("REQ_LOCK_OVERRIDDEN", {i["rule_id"] for i in ir.validate(wrong)})
        self.assertTrue(prompt_ast.build(wrong)["shots"][1]["constraint_coverage"]["unconsumed_locked_constraints"])

    def test_missing_shot_performance_cannot_be_recovered_from_the_wrong_block(self):
        self.intent["shots"][0]["performance"] = "听见报时后停顿。"
        compile_production(to_compiler_input(self.intent), self.plan)
        path = self.plan / "04_prompt_packages.jsonl"
        packages = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        blocks = next(p["blocks"] for p in packages if p["role"] == "video_candidate")
        blocks["action"] = blocks["action"].replace("听见报时后停顿。", "")
        blocks["negative"] += "听见报时后停顿。"
        path.write_text("\n".join(json.dumps(p) for p in packages), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "performance"):
            ir.build(str(self.plan))


class TimelineTests(unittest.TestCase):
    def setUp(self):
        self.doc = read(ROOT / "tests/fixtures/ir_matrix/empty_shot.json")
        self.shot = self.doc["shots"][0]

    def blocks(self):
        return {i["rule_id"] for i in ir.validate(self.doc) if i["severity"] == "BLOCK"}

    def test_timeline_cannot_hide_overlap_gap_empty_or_reversed_beats(self):
        for intervals in ([], [(0, 3), (2, 4), (5, 6)], [(0, 6), (5, 4)], [(0, 0), (0, 6)],
                          [(float("nan"), 6)], [(False, 6)], [(0, float("inf"))]):
            with self.subTest(intervals=intervals):
                self.shot["timeline"]["beats"] = [dict(start_sec=a, end_sec=b, action="水滴") for a, b in intervals]
                self.assertIn("SHOT_DURATION_INVALID", self.blocks())

    def test_project_duration_rejects_falsey_and_nonfinite(self):
        for value in ("oops", True, 0, -1, float("nan"), float("inf")):
            with self.subTest(value=value):
                self.doc["project"]["delivery"]["duration_sec"]["value"] = value
                self.assertIn("PROJECT_DURATION_INVALID", self.blocks())

    def test_duplicate_id_and_out_of_scope_negative(self):
        self.doc["shots"].append(copy.deepcopy(self.shot))
        self.assertIn("SHOT_ID_INVALID", self.blocks())
        self.doc["shots"][1]["shot_id"] = "elsewhere"
        self.doc["requirements"] = [{"field_path": "shots.*.negative", "operator": "prohibits",
                                     "value": "红色雨伞", "shots": [self.shot["shot_id"]]}]
        self.assertIn("红色雨伞", ir.render_shot(self.shot, self.doc))
        self.assertNotIn("红色雨伞", ir.render_shot(self.doc["shots"][1], self.doc))

    def test_negations_are_not_positive_events(self):
        self.shot["timeline"]["beats"][0]["action"] = "吉他与其他静物，画面不出现人物。无对白，禁止配乐。"
        self.shot["camera_spec"]["value"]["camera_movement"] = "fixed"
        self.shot["camera_movement"] = {"value": "固定机位，禁止推拉。"}
        self.shot["audio_policy"]["deny"] = ["人声", "音乐"]
        for rule in ("SHOT_PRESENCE_CONFLICT", "CAMERA_MOTION_CONFLICT", "AUDIO_POLICY_VIOLATION"):
            self.assertNotIn(rule, self.blocks())
        self.shot["timeline"]["beats"][0]["action"] += "随后她开始说话，响起配乐。"
        self.shot["camera_movement"] = {"value": "先固定，再缓慢推近。"}
        self.assertTrue({"SHOT_PRESENCE_CONFLICT", "CAMERA_MOTION_CONFLICT",
                         "AUDIO_POLICY_VIOLATION"} <= self.blocks())

    def test_field_specific_ast_consumption(self):
        self.shot["purpose"]["value"] = "钟声"
        self.shot["audio_policy"]["allow"] = ["风声"]
        self.doc["requirements"] = [{"field_path": "shots.*.sound", "operator": "contains",
                                     "value": "钟声", "locked": True, "strength": "hard", "requirement_id": "R"}]
        ast = prompt_ast.build(self.doc)
        self.assertIn("R", ast["shots"][0]["constraint_coverage"]["unconsumed_locked_constraints"])

    def test_locked_duration_and_fps_cannot_drift(self):
        for field, locked in (("duration_sec", 8), ("fps", 30), ("aspect_ratio", "9:16")):
            with self.subTest(field=field):
                self.doc["requirements"] = [{"field_path": "delivery." + field, "operator": "equals",
                                             "value": locked, "locked": True, "strength": "hard", "requirement_id": "R"}]
                self.assertIn("REQ_LOCK_OVERRIDDEN", self.blocks())

    def test_direct_project_lock_applies_to_each_shot_even_without_a_requirement_row(self):
        self.shot["delivery"]["fps"] = 30
        self.assertIn("REQ_LOCK_OVERRIDDEN", self.blocks())

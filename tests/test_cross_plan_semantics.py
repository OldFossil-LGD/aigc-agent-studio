"""Exercise same-ID batch swaps and malformed on-disk inputs offline."""

import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.compile_intent_delivery import compile_intent_delivery
from scripts.verify_delivery_semantics import verify_delivery


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "verify_delivery_semantics.py"
DRAFT = "13_Draft_Prompt.md"
VIEW = "15_Canonical_Prompt.md"
GRAPH = "03_shot_graph_plan.json"
PACKAGES = "04_prompt_packages.jsonl"


class CrossPlanSemantics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.old, cls.new = cls.root / "A", cls.root / "B"
        cls.a = json.loads((ROOT / "samples/papercut_empty_shot_intent.json").read_text(encoding="utf-8"))
        cls.b = copy.deepcopy(cls.a)
        cls.b["decisions"]["visual_style"]["value"]["text"] = "黑白木刻，刀痕粗粝"
        cls.b["shots"][0]["description"] = "时钟的影子从左向右扫过一扇窗。"
        cls.intent = cls.root / "B.json"
        cls.intent.write_text(json.dumps(cls.b, ensure_ascii=False), encoding="utf-8")
        cls.first = compile_intent_delivery(cls.a, cls.old, draft=True)
        cls.second = compile_intent_delivery(cls.b, cls.new, draft=True)

    def cli(self, *args):
        return subprocess.run([sys.executable, "-B", "-X", "utf8", str(CLI),
                               "--intent", str(self.intent), "--out", str(self.new),
                               "--markdown", str(self.new / DRAFT), *map(str, args)],
                              capture_output=True, encoding="utf-8")

    def test_cli_rejects_swapped_draft_view_and_graph(self):
        for option, name in (("--markdown", DRAFT), ("--markdown", VIEW), ("--graph", GRAPH)):
            with self.subTest(name=name):
                good = self.cli(option, self.new / name)
                self.assertEqual(good.returncode, 0, good.stderr or good.stdout)
                bad = self.cli(option, self.old / name)
                self.assertEqual(bad.returncode, 1, bad.stderr or bad.stdout)
                self.assertEqual(json.loads(bad.stdout)["status"], "FAIL")

    def test_style_and_description_each_bind_the_actual_body(self):
        for field in ("text", "technique", "description"):
            intent = copy.deepcopy(self.a)
            if field == "description":
                intent["shots"][0][field] = self.b["shots"][0][field]
            else:
                intent["decisions"]["visual_style"]["value"][field] = "水墨留白"
            for view in (DRAFT, VIEW):
                with self.subTest(field=field, view=view):
                    result = verify_delivery(intent, self.first["prompts"], None,
                                             (self.old / view).read_text(encoding="utf-8"))
                    surfaces = {f.get("surface") for f in result["failures"]}
                    self.assertTrue({"candidate_package", "final_markdown"} <= surfaces, result["failures"])

    def test_snapshot_must_match_even_when_binding_and_constraints_still_match(self):
        graph = copy.deepcopy(self.second["graph"])
        record = next(r for r in graph["production_records"].values()
                      if r["source_prompt_package"]["role"] == "video_candidate")
        record["source_prompt_package"]["blocks"]["visual"] += "日落。"
        result = verify_delivery(self.b, self.second["prompts"], graph,
                                 (self.new / VIEW).read_text(encoding="utf-8"))
        self.assertIn("GRAPH_PROMPT_PACKAGE_MISMATCH", {f["code"] for f in result["failures"]})

    def test_shortened_source_cannot_use_an_old_longer_view(self):
        for field in ("description", "text"):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as out:
                task = copy.deepcopy(self.a)
                if field == "description":
                    shot = task["shots"][0]
                    shot[field] = shot[field].split("，")[0]
                else:
                    style = task["decisions"]["visual_style"]["value"]
                    style[field] = style[field].split("：")[0]
                fresh = compile_intent_delivery(task, Path(out), draft=True)
                self.assertEqual(fresh["verification"]["status"], "PASS")
                for view in (DRAFT, VIEW):
                    result = verify_delivery(task, fresh["prompts"], fresh["graph"],
                                             (self.old / view).read_text(encoding="utf-8"))
                    self.assertEqual(result["status"], "FAIL")

    def test_recorded_package_cannot_be_omitted(self):
        prompts = [p for p in self.first["prompts"] if p["role"] != "selection"]
        check = verify_delivery(self.a, prompts, self.first["graph"],
                                (self.old / DRAFT).read_text(encoding="utf-8"))
        self.assertIn("GRAPH_PROMPT_PACKAGE_MISSING", {f["code"] for f in check["failures"]})

    def test_old_movement_cannot_survive_its_withdrawal_in_a_new_batch(self):
        earlier = copy.deepcopy(self.b)
        earlier["shots"][0]["motion_path"] = "阴影从右向左扫。"
        with tempfile.TemporaryDirectory() as out:
            compile_intent_delivery(earlier, Path(out), draft=True)
            for name in (DRAFT, VIEW):
                with self.subTest(name=name):
                    result = self.cli("--markdown", Path(out) / name)
                    self.assertEqual(result.returncode, 1, result.stdout)
                    self.assertIn("DELIVERY_BODY_MISMATCH", result.stdout)

    def test_english_prohibition_does_not_hide_a_later_assertion(self):
        from scripts.production_ir import craft_conflicts
        text = "Rain only; no human voices, dialogue, narration or music."
        policy = dict(mode="ambience_only", deny=["music"])
        self.assertFalse(craft_conflicts({"sound_craft": text}, True, policy))
        for suffix in (" Narration starts.", " Music starts."):
            self.assertIn("AUDIO_POLICY_VIOLATION", craft_conflicts({"sound_craft": text + suffix}, True, policy))

    def test_english_empty_shot_rejects_visible_performers_but_not_negations(self):
        task = json.loads((ROOT / "samples/papercut_empty_shot_intent.en.json").read_bytes())
        for action, expected in (("A woman walks into the frame.", "FAIL"),
                                 ("No people appear. A child enters.", "FAIL"),
                                 ("No woman in the frame.", "PASS"),
                                 ("An ornamental clock shows a Roman numeral.", "PASS")):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as folder:
                task["shots"][0]["performance"] = action
                check = compile_intent_delivery(task, Path(folder), draft=True)["verification"]
                self.assertEqual(check["status"], expected, check["failures"])
                if expected == "FAIL":
                    self.assertIn("SHOT_PRESENCE_CONFLICT", {row["code"] for row in check["failures"]})

    def test_extra_positive_instructions_in_delivered_blocks(self):
        for view, action, sound in ((DRAFT, "action", "sound"), (VIEW, "9 · 时间线", "11 · 声音")):
            text = (self.old / view).read_text(encoding="utf-8")
            for key, addition, code in ((action, "一个女人走近。", "SHOT_PRESENCE_CONFLICT"),
                                        (sound, "配乐渐强。", "AUDIO_POLICY_VIOLATION")):
                with self.subTest(view=view, key=key):
                    marker = f"【{key}】"
                    changed = text.replace(marker, marker + "\n" + addition)
                    check = verify_delivery(self.a, self.first["prompts"], self.first["graph"], changed)
                    self.assertIn(code, {f["code"] for f in check["failures"]})

    def test_manual_input_without_records_and_proposed_style(self):
        intent = {"decisions": {"visual_style": {"source": "agent_proposed", "locked": False,
                                                "value": {"text": "版画"}}},
                  "shots": [{"id": "s", "description": "一只船。"}]}
        package = {"prompt_format": "prompt-package/v1", "node_id": "n", "shot_id": "s",
                   "role": "video_candidate", "blocks": {"action": "一只船。"}}
        graph = {"nodes": [{"id": "n", "shot_id": "s", "role": "video_candidate"}]}
        result = verify_delivery(intent, [package], graph, "## s\n一只船。")
        self.assertEqual(result["status"], "PASS", result["failures"])

    def test_malformed_fields_replace_existing_pass_report(self):
        report = self.root / "result.json"
        for field, value in (("settings", "wrong"), ("blocks", 123), ("missing_blocks", True),
                             ("constraint_evidence", 42)):
            with self.subTest(field=field):
                good = self.cli("--report", report)
                self.assertEqual(good.returncode, 0, good.stdout)
                self.assertEqual(json.loads(report.read_text(encoding="utf-8"))["status"], "PASS")
                graph = field == "settings"
                data = copy.deepcopy(self.second["graph" if graph else "prompts"])
                rows = data["nodes"] if graph else data
                next(x for x in rows if x["role"] == "video_candidate")[field] = value
                path = self.root / (GRAPH if graph else PACKAGES)
                raw = json.dumps(data) if graph else "\n".join(map(json.dumps, data))
                path.write_text(raw, encoding="utf-8")
                run = self.cli("--graph" if graph else "--packages", path, "--report", report)
                saved = json.loads(report.read_text(encoding="utf-8"))
                self.assertEqual(saved["status"], "FAIL", run.stderr)
                self.assertEqual(run.returncode, 2, run.stdout)
                self.assertEqual(saved["failures"], json.loads(run.stdout)["failures"])
                self.assertIn(field, saved["failures"][0]["message"])
                self.assertEqual(path.read_text(encoding="utf-8"), raw)

    def test_empty_and_sound_locks_reject_affirmative_craft_only(self):
        for key, positive, negative, code in (
            ("performance", "一个女人出现在画面中央，她抬手擦眼泪。", "画面不出现人物。", "SHOT_PRESENCE_CONFLICT"),
            ("sound_craft", "配乐逐渐响起。", "不加音乐，只留雨声。", "AUDIO_POLICY_VIOLATION"),
        ):
            for text, conflict in ((positive, True), (negative, False)):
                with self.subTest(text=text), tempfile.TemporaryDirectory() as out:
                    task = copy.deepcopy(self.a)
                    task["shots"][0][key] = text
                    check = compile_intent_delivery(task, Path(out), draft=True)["verification"]
                    self.assertEqual(code in {f["code"] for f in check["failures"]}, conflict, check["failures"])
                    self.assertEqual(check["status"], "FAIL" if conflict else "PASS", check["failures"])

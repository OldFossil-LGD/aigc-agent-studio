"""Regression tests for on-disk delivery, repeated runs and the standard view."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import canonical_prompt as canonical
from scripts import compile_intent_delivery as entry
from scripts import compile_production as compiler

ROOT = Path(__file__).resolve().parents[1]


class DeliveryReruns(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name)
        self.task = json.loads((ROOT / 'samples/papercut_empty_shot_intent.json').read_text(encoding='utf-8'))

    def compile(self, **options):
        return entry.compile_intent_delivery(self.task, self.out, **options)

    def approved(self, **options):
        # Exercise publication only. Source evidence is separately covered by test_bound_delivery_review.
        with patch('scripts.delivery_review.evaluate_delivery_review', return_value={'delivery_ready': True}):
            return self.compile(**options)

    def test_claim_failure_cannot_reuse_old_delivery(self):
        self.approved()
        self.task['goal'] += ' 更换版本'
        with patch.object(compiler, 'lint_payload', return_value=['invalid claim']):
            with self.assertRaisesRegex(RuntimeError, 'claim'):
                self.compile(draft=True)
        for name in (entry.COPYABLE_MARKDOWN, entry.DELIVERY_PACKAGE, entry.VERIFICATION_REPORT):
            self.assertFalse((self.out / name).exists(), name)
        self.assertTrue((self.out / '13_Previous_Final_Prompt.unverified.md').is_file())

    def test_bad_json_or_invalid_handoff_cannot_leave_a_current_pass(self):
        source = self.out / 'input.json'
        for raw in ('{', '{}', '{"task_type":"full_film",' + json.dumps(self.task)[1:]):
            with self.subTest(raw=raw):
                self.approved()
                source.write_text(raw, encoding='utf-8')
                run = subprocess.run([sys.executable, '-B', '-X', 'utf8', entry.__file__,
                                      str(source), '--out', str(self.out), '--draft'], capture_output=True)
                self.assertNotEqual(run.returncode, 0)
                for name in (entry.COPYABLE_MARKDOWN, entry.DELIVERY_PACKAGE, entry.VERIFICATION_REPORT):
                    self.assertFalse((self.out / name).exists(), name)
                self.assertEqual(source.read_text(encoding='utf-8'), raw)
                self.assertTrue(list(self.out.glob('.previous-delivery-*/14_delivery_verification.json')))

    def test_canonical_readback_refuses_a_different_package_or_graph(self):
        for name in ('01_production_contract.json', '02_asset_graph_plan.json',
                     '03_shot_graph_plan.json', '04_prompt_packages.jsonl'):
            def corrupt(*args, **kwargs):
                result = compiler.compile_production(*args, **kwargs)
                (self.out / name).write_text('{}\n', encoding='utf-8')
                return result

            with self.subTest(name=name), patch.object(entry, 'compile_production', side_effect=corrupt):
                with self.assertRaisesRegex(RuntimeError, name):
                    self.compile(draft=True)
                self.assertFalse((self.out / entry.VERIFICATION_REPORT).exists())

    def test_existing_user_final_prevents_any_overwrite(self):
        for name in (entry.COPYABLE_MARKDOWN, '01_production_contract.json'):
            (self.out / name).write_text('手工稿', encoding='utf-8')
        with self.assertRaises(RuntimeError):
            self.compile(draft=True)
        self.assertEqual((self.out / '01_production_contract.json').read_text(encoding='utf-8'), '手工稿')

    def test_formal_rejection_propagates_instead_of_reusing_draft_pass(self):
        def reject_final(task, packages, graph, text):
            reject = text.startswith('# 最终提示词')
            return {'status': 'FAIL' if reject else 'PASS', 'failures': ['rejected'] if reject else []}
        with patch.object(entry, 'verify_delivery', side_effect=reject_final):
            result = self.approved()
        self.assertEqual(result['verification']['status'], 'FAIL')
        self.assertFalse(result['delivery']['claims']['delivery_semantics_verified'])
        self.assertFalse((self.out / entry.COPYABLE_MARKDOWN).exists())

    def test_canonical_final_and_hashes_bind_the_actual_bytes(self):
        (self.out / 'unrelated.md').write_text('unrelated', encoding='utf-8')
        result = self.approved(canonical_13=True)
        path = Path(result['copyable_markdown'])
        self.assertEqual(path.name, entry.COPYABLE_MARKDOWN)
        self.assertIn('【9 · 时间线】', path.read_text(encoding='utf-8'))
        report = json.loads((self.out / entry.VERIFICATION_REPORT).read_text(encoding='utf-8'))
        for name in (path.name, '03_shot_graph_plan.json', '04_prompt_packages.jsonl'):
            self.assertEqual(report['verified_artifacts_sha256'][name],
                             hashlib.sha256((self.out / name).read_bytes()).hexdigest())
        self.assertNotIn('unrelated.md', result['delivery']['artifacts'])

    def test_canonical_projection_failure_is_visible(self):
        self.compile(draft=True)
        with patch.object(canonical, 'render_many', side_effect=ValueError('projection failed')):
            with self.assertRaisesRegex(ValueError, 'projection failed'):
                self.compile(draft=True, canonical_13=True)
        self.assertFalse((self.out / entry.VERIFICATION_REPORT).exists())

    def test_placeholders_do_not_inflate_coverage(self):
        result = self.compile(draft=True)
        rows = canonical.project(result['prompts'])
        self.assertEqual(rows[5]['status'], 'unfilled')
        self.assertEqual(rows[4]['status'], 'partial')
        view = (self.out / entry.CANONICAL_MARKDOWN).read_text(encoding='utf-8')
        self.assertNotIn('全部有据', view)
        self.assertIn('画幅 9:16', view)
        self.assertIn('焦段 N/A', view)

    def test_single_node_view_keeps_settings_extras_and_node_id(self):
        source = self.out / 'single.jsonl'
        source.write_text(json.dumps(canonical.THIN[0]), encoding='utf-8')
        text = canonical.render_from_file(source)
        for fragment in ('## shot_01__video_candidate_A', '【可复制设置】', '画幅 9:16', '【附 · duration】'):
            self.assertIn(fragment, text)

    def test_node_reference_cleanup_preserves_mixed_lines_and_does_not_mutate_04(self):
        package = {'role': 'video_candidate', 'node_id': 's__video_candidate_A',
                   'blocks': {'action': '停住脚步。 引用：{{Node "a"}} / {{Node "b"}}',
                              'material_roles': ['保留玻璃反光。', '引用： {{Node "a"}}']}}
        ordinary = entry.build_copyable_markdown([package])
        self.assertIn('停住脚步。', ordinary)
        standard = entry.build_standard_markdown([package])
        for view in (ordinary, standard):
            self.assertNotIn('{{Node', view)
            self.assertIn('停住脚步。', view)
            self.assertIn('保留玻璃反光。', view)
        self.assertIn('{{Node', package['blocks']['action'])

    def test_unresolved_reference_inside_an_action_cannot_silently_erase_that_action(self):
        bad = '她指着 {{Node "missing"}} 说了一句。'
        actual = entry.build_copyable_markdown([{'role': 'video_candidate', 'node_id': 's__video_candidate_A',
                                                'blocks': {'action': bad}}])
        self.assertIn(bad, actual)
        self.assertIn('{{Node', actual)

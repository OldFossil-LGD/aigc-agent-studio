"""Mechanical review evidence, including negative cases that keep all hashes current."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.delivery_review import evaluate_delivery_review
from tests.review_fixture import mechanical_review

ROOT = Path(__file__).resolve().parents[1]


class ReviewEvidenceScope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.capture = Path(temp.name)
        cls.task = {
            'intent_format': 'intent-handoff/v1', 'task_type': 'prompt_only', 'goal': '检查人物表情与机位',
            'decisions': {'delivery_scope': {'value': 'prompt_only', 'source': 'user_explicit'},
                          'visual_style': {'value': {'text': '胶片颗粒质感', 'register': 'photoreal'}}},
            'shots': [{'id': 'S1', 'shot_kind': 'character', 'description': '甲抿嘴然后眨眼',
                       'metadata': {'notes': '内部审批记录'}},
                      {'id': 'S2', 'shot_kind': 'character', 'description': '乙低头然后离开',
                       'performance': '乙眉头微微舒展'}],
            'constraints': [{'id': 'c_camera', 'kind': 'camera', 'shots': ['S1', 'S2'], 'text': '固定镜头'},
                            {'id': 'c_second', 'kind': 'camera', 'shots': ['S2'], 'text': '机位降低到桌面'}],
        }
        packages = [
            {'shot_id': 'S1', 'role': 'video_candidate', 'blocks': {'action': '甲抿嘴', 'camera': '固定机位'}},
            {'shot_id': 'S2', 'role': 'video_candidate', 'goal': '甲抿嘴', 'node_id': 'metadata_only',
             'blocks': {'action': ['乙低头', '缓缓离开'], 'camera': '固定机位'}},
        ]
        cls.artifacts = {'prompt_packages': json.dumps(packages, ensure_ascii=False, sort_keys=True, separators=(',', ':'))}
        cls.record = mechanical_review(ROOT, cls.task, cls.artifacts, cls.capture)

    def setUp(self):
        self.review = copy.deepcopy(self.record)
        self.rows = {d['requirement_ids'][0]: d for d in self.review['decisions']}

    def check(self, valid, reason=''):
        result = evaluate_delivery_review(ROOT, self.task, self.artifacts, self.review,
                                          capture_root=self.capture, session_id='mechanical-test-session')
        self.assertEqual(result['delivery_ready'], valid, result)
        self.assertFalse(result['generation_authorized'])
        if reason:
            self.assertIn(reason, ' '.join(result['failures']))

    def test_shared_excerpt_valid_only_when_present_in_each_shot(self):
        self.rows['c_camera']['applied_to'] = [{'artifact': 'prompt_packages', 'text': '固定机位'}]
        self.check(True)
        self.rows['c_camera']['applied_to'][0]['text'] = '甲抿嘴'
        self.check(False, 'S2')

    def test_shot_cannot_borrow_other_shot_or_its_own_metadata(self):
        self.rows['S2:shot_kind']['applied_to'][0]['text'] = '甲抿嘴'
        self.check(False, 'S2')

    def test_grouped_decision_requires_all_shots(self):
        first, second = self.rows['S1:shot_kind'], self.rows['S2:shot_kind']
        first['requirement_ids'].extend(second['requirement_ids'])
        self.review['decisions'].remove(second)
        self.check(False, 'S2')
        first['applied_to'].append({'artifact': 'prompt_packages', 'text': '缓缓离开'})
        self.check(True)

    def test_keys_and_non_body_values_are_not_output_excerpts(self):
        for text in ('shot_id', 'action', 'metadata_only', 'video_candidate'):
            with self.subTest(text=text):
                self.rows['S2:shot_kind']['applied_to'][0]['text'] = text
                self.check(False, 'prompt package blocks')

    def test_task_keys_metadata_and_endpoint_are_not_task_excerpts(self):
        row = self.rows['S1:shot_kind']
        for text in ('goal', 'intent-handoff/v1', 'prompt_only', 'c_camera', 'user_explicit',
                     '内部审批记录', 'photoreal'):
            with self.subTest(text=text):
                row.update(task_evidence=[text], rationale=text)
                self.check(False, 'current-task evidence')

    def test_task_quotes_respect_shot_scope_even_with_correct_output(self):
        row = self.rows['S1:shot_kind']
        for text in ('甲抿嘴然后眨眼', '固定镜头', '胶片颗粒质感', self.task['goal']):
            with self.subTest(shared_or_own=text):
                row.update(task_evidence=[text], rationale=text)
                self.check(True)
        for text in ('乙低头然后离开', '乙眉头微微舒展', '机位降低到桌面'):
            with self.subTest(wrong_shot=text):
                row.update(task_evidence=[text], rationale=text)
                self.check(False, 'current-task evidence')

    def test_grouped_task_quotes_cover_each_target(self):
        row = self.rows['c_camera']
        row.update(task_evidence=['乙低头然后离开'], rationale='乙低头然后离开')
        self.check(False, 'S1')
        row.update(task_evidence=['乙低头然后离开', '甲抿嘴然后眨眼'], rationale='甲抿嘴然后眨眼，乙低头然后离开')
        self.check(True)

    def test_reasons_and_rationales_require_nonblank_strings(self):
        row = self.rows['S1:shot_kind']
        for value in (None, '  ', False, [self.task['goal']]):
            with self.subTest(value=value):
                self.review['consideration'][0]['reason'] = value
                self.check(False, 'applicability reason')
                self.review['consideration'][0]['reason'] = self.record['consideration'][0]['reason']
                row['rationale'] = value
                self.check(False, 'rationale missing')


class ReviewOutputPaths(unittest.TestCase):
    def test_review_inputs_with_duplicate_keys_cannot_hide_unresolved_items(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            task, review, output = [root / name for name in ('task', 'review', 'artifact')]
            output.write_text('text', encoding='utf-8')
            for bad in (task, review):
                task.write_bytes(b'{}')
                review.write_bytes(b'{}')
                bad.write_bytes(b'{"unresolved":["missing"],"unresolved":[]}')
                proc = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(ROOT / 'scripts/delivery_review.py'),
                                       '--session', 'unit-test', '--capture-root', temp, '--task', str(task),
                                       '--review', str(review), '--artifact', str(output)],
                                      capture_output=True, encoding='utf-8')
                self.assertEqual(proc.returncode, 1)
                self.assertIn('unresolved', json.loads(proc.stdout)['failures'][0])

    def test_output_preserves_all_inputs_even_on_rejection(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            inputs = [root / name for name in ('task', 'review', 'artifact')]
            cmd = [sys.executable, '-B', '-X', 'utf8', str(ROOT / 'scripts/delivery_review.py'),
                   '--session', 'test', '--capture-root', temp]
            for path in inputs:
                path.write_bytes(b'{}')
                cmd.extend(['--' + path.name, str(path)])
            alias = root / 'alias'
            alias.hardlink_to(inputs[-1])
            report = root / 'output.json'
            for output in [*inputs, alias, report]:
                with self.subTest(output=output):
                    run = subprocess.run([*cmd, '--out', str(output)], text=True, encoding='utf-8',
                                         capture_output=True, timeout=30)
                    self.assertEqual(run.returncode, 1, run.stderr)
                    result = json.loads(run.stdout)
                    if output == report:
                        self.assertEqual(json.loads(report.read_text(encoding='utf-8')), result)
                    else:
                        self.assertIn('--out', result['failures'][0])
                    for path in inputs:
                        self.assertEqual(path.read_bytes(), b'{}')

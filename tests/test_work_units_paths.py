"""Path-safety and CLI-error tests for work_units cache handling."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.work_units import _cache_file, build_units, run_cli

ROOT = Path(__file__).resolve().parents[1]


class WorkUnitsPathTests(unittest.TestCase):
    def test_plain_node_ids_keep_backward_compatible_cache_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / 'cache'
            cache.mkdir()
            target = _cache_file(cache, 'shot_01__video_candidate_A')
            self.assertEqual(target.name, 'shot_01__video_candidate_A.json')
            self.assertEqual(target.parent, cache.resolve())

    def test_separator_absolute_and_dotdot_ids_are_hashed_inside_cache_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / 'cache'
            cache.mkdir()
            for raw in ('../escaped', '..\\escaped', 'C:/abs/escape', 'a/b', 'node with space', '..'):
                with self.subTest(raw=raw):
                    target = _cache_file(cache, raw)
                    self.assertEqual(target.parent, cache.resolve())
                    self.assertEqual(len(target.name), 64 + len('.json'))

    def test_build_units_never_writes_outside_cache_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / 'cache'
            graph = {'nodes': [{'id': '../escaped', 'type': 'video'},
                               {'id': 'C:/abs/escape', 'type': 'video'}]}
            result = build_units(graph, 'project', '', cache, offline=True, limit=None)
            self.assertEqual(result['units_total'], 0)
            self.assertFalse((root / 'escaped.json').exists())
            files = [p for p in root.rglob('*') if p.is_file()]
            self.assertEqual([], files)

    def test_missing_cli_returns_actionable_error_instead_of_raising(self):
        code, payload, message = run_cli('', ['project', 'p'])
        self.assertEqual(2, code)
        self.assertIsNone(payload)
        self.assertIn('missing libtv executable', message)

    def test_missing_home_does_not_resolve_a_cwd_relative_libtv(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cwd = root / 'cwd'
            bindir = root / 'bin'
            cwd.mkdir(); bindir.mkdir()
            (cwd / 'libtv.exe').write_bytes(b'fake executable')
            env = dict(os.environ, PYTHONPATH=str(ROOT), PATH=str(bindir),
                       PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
            for name in ('HOME', 'USERPROFILE', 'HOMEDRIVE', 'HOMEPATH'):
                env.pop(name, None)
            proc = subprocess.run(
                [sys.executable, '-c', 'import scripts.work_units as w; print(w.DEFAULT_CLI)'],
                cwd=str(cwd), env=env, capture_output=True, text=True, encoding='utf-8',
                errors='replace', timeout=30)
            self.assertEqual(0, proc.returncode, proc.stderr[-500:])
            self.assertEqual('', proc.stdout.strip())


if __name__ == '__main__':
    unittest.main()

"""Uniform CLI contract: every executable script must answer --help with exit 0."""

from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'


def _cli_scripts():
    result = []
    for path in sorted(SCRIPTS.glob('*.py')):
        text = path.read_text(encoding='utf-8')
        if re.search(r"if\s+__name__\s*==\s*['\"]__main__['\"]", text):
            result.append(path)
    return result


class CliHelpContractTests(unittest.TestCase):
    def test_every_cli_entrypoint_answers_help_with_exit_zero(self):
        env = dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
        scripts = _cli_scripts()
        self.assertGreaterEqual(len(scripts), 70)

        def probe(path):
            proc = subprocess.run([sys.executable, str(path), '--help'], cwd=str(ROOT),
                                  capture_output=True, text=True, encoding='utf-8',
                                  errors='replace', timeout=30, env=env)
            return path.name, proc.returncode, proc.stdout or '', proc.stderr or ''

        failures = []
        with ThreadPoolExecutor(max_workers=8) as pool:
            for name, rc, stdout, stderr in pool.map(probe, scripts):
                output = (stdout + stderr).strip()
                if (rc != 0 or not stdout.strip() or stderr.strip()
                        or stdout.strip() == 'None'
                        or 'Traceback (most recent call last)' in output):
                    failures.append((name, rc, repr(stdout[-200:]), repr(stderr[-200:])))
        self.assertEqual([], failures, failures[:5])


class CliErrorContractTests(unittest.TestCase):
    def test_script_lint_rejects_non_utf8_input_without_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'bad.md'
            target.write_bytes(b'\xff\xfe\x00bad')
            env = dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
            proc = subprocess.run([sys.executable, str(SCRIPTS / 'script_lint.py'), str(target)],
                                  cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8',
                                  errors='replace', timeout=30, env=env)
        output = (proc.stdout or '') + (proc.stderr or '')
        self.assertEqual(2, proc.returncode, output)
        self.assertIn('UTF-8', output)
        self.assertNotIn('Traceback (most recent call last)', output)


if __name__ == '__main__':
    unittest.main()

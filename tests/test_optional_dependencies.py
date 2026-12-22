"""Optional media dependencies must not break imports, --help, or missing-HOME import."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MEDIA_SCRIPTS = ('consensus_cuts.py', 'film_contact_sheets.py', 'reverse_shotlist.py', 'subtitle_bands.py')


class OptionalDependencyTests(unittest.TestCase):
    def test_media_modules_import_and_help_work_when_optional_deps_are_absent(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ('cv2', 'numpy', 'imageio_ffmpeg'):
                (Path(tmp) / (name + '.py')).write_text("raise ImportError('optional dependency shim')\n", encoding='utf-8')
            env = dict(os.environ, PYTHONPATH=tmp, PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
            import_code = ('import scripts.consensus_cuts, scripts.film_contact_sheets, '
                           'scripts.reverse_shotlist, scripts.subtitle_bands')
            imported = subprocess.run([sys.executable, '-c', import_code], cwd=str(ROOT),
                                      capture_output=True, text=True, encoding='utf-8',
                                      errors='replace', timeout=30, env=env)
            self.assertEqual(0, imported.returncode, imported.stderr[-500:])
            for script in MEDIA_SCRIPTS:
                with self.subTest(script=script):
                    proc = subprocess.run([sys.executable, str(ROOT / 'scripts' / script), '--help'],
                                          cwd=str(ROOT), capture_output=True, text=True,
                                          encoding='utf-8', errors='replace', timeout=30, env=env)
                    self.assertEqual(0, proc.returncode, proc.stderr[-300:])
                    self.assertIn('usage:', (proc.stdout + proc.stderr).lower())

    def test_work_units_imports_without_home_environment(self):
        env = dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
        for name in ('HOME', 'USERPROFILE', 'HOMEDRIVE', 'HOMEPATH'):
            env.pop(name, None)
        proc = subprocess.run([sys.executable, '-c', 'import scripts.work_units as w; print(w.DEFAULT_CLI)'],
                              cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8',
                              errors='replace', timeout=30, env=env)
        self.assertEqual(0, proc.returncode, proc.stderr[-500:])
        self.assertFalse(proc.stdout.strip().startswith('.libtv'))

    def test_media_cli_without_deps_prints_hint_without_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shims = root / 'shims'
            shims.mkdir()
            for name in ('cv2', 'numpy', 'imageio_ffmpeg'):
                (shims / (name + '.py')).write_text("raise ImportError('optional dependency shim')\n", encoding='utf-8')
            env = dict(os.environ, PYTHONPATH=str(shims), PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
            commands = {
                'consensus_cuts.py': ['dummy.mp4', '--shots', str(root / 'shots.json'), '--out', str(root / 'out')],
                'film_contact_sheets.py': ['dummy.mp4', '--out', str(root / 'out')],
                'reverse_shotlist.py': ['dummy.mp4', '--out', str(root / 'out')],
                'subtitle_bands.py': ['dummy.mp4', '--out', str(root / 'out')],
            }
            for script, args in commands.items():
                with self.subTest(script=script):
                    proc = subprocess.run([sys.executable, str(ROOT / 'scripts' / script)] + args,
                                          cwd=str(ROOT), capture_output=True, text=True,
                                          encoding='utf-8', errors='replace', timeout=30, env=env)
                    output = (proc.stdout or '') + (proc.stderr or '')
                    self.assertEqual(1, proc.returncode, output)
                    self.assertIn('缺少可选依赖', output)
                    self.assertIn('pip install', output)
                    self.assertNotIn('Traceback (most recent call last)', output)
                    self.assertFalse((root / 'out').exists())


if __name__ == '__main__':
    unittest.main()

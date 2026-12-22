"""Structural regression checks for the scripts/ package."""

from __future__ import annotations

import ast
import hashlib
from collections import defaultdict
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
MIN_BODY_CHARS = 40


def _top_level_functions():
    for path in sorted(SCRIPTS.glob('*.py')):
        source = path.read_text(encoding='utf-8')
        tree = ast.parse(source, filename=str(path))
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                body = '\n'.join(ast.unparse(stmt) for stmt in node.body)
                yield path.name, node.name, node.lineno, body


class CodeStructureTests(unittest.TestCase):
    def test_all_script_modules_parse(self):
        for path in sorted(SCRIPTS.glob('*.py')):
            with self.subTest(script=path.name):
                ast.parse(path.read_text(encoding='utf-8'), filename=str(path))

    def test_no_duplicate_top_level_function_bodies(self):
        groups = defaultdict(list)
        for filename, name, lineno, body in _top_level_functions():
            if len(body) < MIN_BODY_CHARS:
                continue
            digest = hashlib.sha1(body.encode('utf-8')).hexdigest()
            groups[digest].append(f'{filename}:{lineno}:{name}')
        duplicates = {digest: items for digest, items in groups.items() if len(items) > 1}
        self.assertEqual(
            {}, duplicates,
            'identical top-level function bodies must live once in scripts/_common.py')

    def test_shared_primitives_expose_the_expected_contract(self):
        from scripts import _common
        for name in (
            'read', 'read_json', 'write_text', 'write_json', 'atomic_write_stream', 'err',
            'write_bytes', 'stable_digest', 'sha256_file', 'blocks_with_flags', 'wants_help',
            'require_modules', 'MissingOptionalDependency', 'blocks_with_lineno',
            'cells', 'format_timestamp',
        ):
            with self.subTest(name=name):
                self.assertTrue(callable(getattr(_common, name, None)))

    def test_no_unclosed_open_read_or_write_expressions(self):
        offenders = []
        for path in sorted(SCRIPTS.glob('*.py')):
            tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
            for node in ast.walk(tree):
                if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and node.func.attr in {'read', 'readlines', 'write', 'writelines'}):
                    continue
                opened = node.func.value
                if not isinstance(opened, ast.Call):
                    continue
                func = opened.func
                is_open = ((isinstance(func, ast.Name) and func.id == 'open')
                           or (isinstance(func, ast.Attribute) and func.attr == 'open'))
                if is_open:
                    offenders.append(f'{path.name}:{node.lineno}')
        self.assertEqual([], offenders,
                         'use a with-block or scripts/_common.py I/O helpers')

    def test_common_module_depends_only_on_the_standard_library(self):
        tree = ast.parse((SCRIPTS / '_common.py').read_text(encoding='utf-8'))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split('.')[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and node.module != '__future__':
                imported.add(node.module.split('.')[0])
        external = sorted(imported - set(sys.stdlib_module_names))
        self.assertEqual([], external, 'scripts/_common.py must remain a stdlib-only base layer')


if __name__ == '__main__':
    unittest.main()

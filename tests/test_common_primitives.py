"""Regression tests for the shared script primitives in scripts/_common.py."""

import hashlib
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts._common import (
    MissingOptionalDependency,
    atomic_write_stream,
    blocks_with_flags,
    blocks_with_lineno,
    cells,
    err,
    format_timestamp,
    read,
    read_json,
    require_modules,
    sha256_file,
    stable_digest,
    wants_help,
    write_bytes,
    write_json,
    write_text,
)


class CommonPrimitiveTests(unittest.TestCase):
    def test_text_and_json_round_trip_creates_parent_dirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            text_path = Path(tmp) / 'nested' / 'sample.txt'
            json_path = Path(tmp) / 'nested' / 'sample.json'
            write_text(text_path, '第一行\n第二行\n')
            self.assertEqual(read(text_path), '第一行\n第二行\n')
            write_json(json_path, {'b': 2, 'a': 1})
            self.assertEqual(json_path.read_text(encoding='utf-8'),
                             '{\n  "a": 1,\n  "b": 2\n}\n')
            self.assertEqual(read_json(json_path), {'a': 1, 'b': 2})

    def test_err_omits_none_but_keeps_explicit_level_and_locations(self):
        row = err('X', 'bad', level='warn', path='a.md', node_id=None, edge_id='e1')
        self.assertEqual(row, {'code': 'X', 'level': 'warn', 'message': 'bad',
                               'path': 'a.md', 'edge_id': 'e1'})

    def test_stable_digest_is_order_independent_and_rejects_nan(self):
        left = stable_digest({'b': [2, 1], 'a': {'y': 2, 'x': 1}})
        right = stable_digest({'a': {'x': 1, 'y': 2}, 'b': [2, 1]})
        self.assertEqual(left, right)
        self.assertEqual(len(left), 64)
        with self.assertRaises(ValueError):
            stable_digest({'bad': float('nan')})

    def test_sha256_file_matches_streamed_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'blob.bin'
            payload = bytes(range(256)) * 9000
            path.write_bytes(payload)
            self.assertEqual(sha256_file(path), hashlib.sha256(payload).hexdigest())

    def test_write_bytes_creates_parent_and_writes_exact_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'nested' / 'blob.bin'
            write_bytes(path, b'\x00\xff\n')
            self.assertEqual(path.read_bytes(), b'\x00\xff\n')

    def test_block_splitters_keep_their_distinct_contracts(self):
        text = 'before\n```text\nA\n```\nafter\n```text\nB'
        bodies, balanced = blocks_with_flags(text)
        self.assertEqual(bodies, ['A', 'B'])
        self.assertFalse(balanced)
        numbered, unclosed = blocks_with_lineno(text)
        self.assertEqual(numbered, [(3, 'A')])
        self.assertTrue(unclosed)

    def test_table_cells_requires_a_markdown_row(self):
        self.assertEqual(cells(' | a | b | '), ['a', 'b'])
        self.assertEqual(cells('not a table row'), [])

    def test_format_timestamp_matches_legacy_media_output(self):
        self.assertEqual(format_timestamp(0), '00:00.00')
        self.assertEqual(format_timestamp(65.432), '01:05.43')

    def test_wants_help_only_matches_explicit_help_flags(self):
        self.assertTrue(wants_help(['--help']))
        self.assertTrue(wants_help(['file.md', '-h']))
        self.assertFalse(wants_help(['--self-test', 'file.md']))
        self.assertFalse(wants_help([]))

    def test_require_modules_raises_import_error_family(self):
        self.assertTrue(issubclass(MissingOptionalDependency, ImportError))
        with self.assertRaises(ImportError) as caught:
            require_modules((('demo-package', None),))
        self.assertIn('pip install demo-package', str(caught.exception))

    def test_write_text_is_atomic_and_cleans_temporary_file_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'report.txt'
            write_text(path, 'old')
            with mock.patch('scripts._common.os.replace', side_effect=OSError('replace failed')):
                with self.assertRaises(OSError):
                    write_text(path, 'new')
            self.assertEqual(path.read_text(encoding='utf-8'), 'old')
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ['report.txt'])

    def test_write_text_keeps_read_only_targets_read_only(self):
        if hasattr(os, 'geteuid') and os.geteuid() == 0:
            self.skipTest('root can overwrite read-only files')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'report.txt'
            write_text(path, 'old')
            os.chmod(path, stat.S_IREAD)
            try:
                with self.assertRaises(PermissionError):
                    write_text(path, 'new')
                self.assertEqual(path.read_text(encoding='utf-8'), 'old')
                self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ['report.txt'])
            finally:
                os.chmod(path, stat.S_IREAD | stat.S_IWRITE)

    def test_atomic_write_stream_cleans_up_when_body_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'stream.bin'
            write_bytes(path, b'old')
            with self.assertRaises(RuntimeError):
                with atomic_write_stream(path, 'wb') as handle:
                    handle.write(b'new')
                    raise RuntimeError('abort')
            self.assertEqual(path.read_bytes(), b'old')
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ['stream.bin'])

    def test_atomic_write_stream_rejects_non_write_modes(self):
        with self.assertRaises(ValueError):
            with atomic_write_stream('unused.txt', 'rb'):
                pass

    def test_atomic_write_stream_text_mode_is_utf8_lf(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'text.txt'
            with atomic_write_stream(path, 'w') as handle:
                handle.write('中\n')
            self.assertEqual(path.read_bytes(), '中\n'.encode('utf-8'))

    def test_atomic_write_handles_deep_windows_parent_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            while len(str(directory)) < 238:
                remaining = 238 - len(str(directory)) - 1
                if remaining <= 0:
                    break
                directory = directory / ('d' * min(30, remaining))
                try:
                    directory.mkdir()
                except OSError as exc:
                    self.skipTest('filesystem cannot create deep path: %s' % exc)
            target = directory / 'a.txt'
            if len(str(target)) > 258:
                self.skipTest('filesystem path too long for this platform')
            write_text(target, 'ok')
            self.assertEqual(target.read_text(encoding='utf-8'), 'ok')


if __name__ == '__main__':
    unittest.main()

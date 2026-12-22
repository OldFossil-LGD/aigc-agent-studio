"""Security and atomicity tests for reverse_shotlist URL downloads."""

import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.reverse_shotlist import fetch, safe_download_name


class DownloadNameTests(unittest.TestCase):
    def test_normal_query_and_trailing_slash_names_are_preserved(self):
        cases = {
            'https://host/media/clip.mp4?token=1': 'clip.mp4',
            'https://host/video/': 'video',
            'https://host/': 'input.mp4',
            'https://host/a/b/c%20d.mp4': 'c d.mp4',
        }
        for url, expected in cases.items():
            with self.subTest(url=url):
                self.assertEqual(safe_download_name(url), expected)

    def test_encoded_and_backslash_traversal_is_reduced_to_a_basename(self):
        cases = {
            'https://host/a/..%2F..%2Fevil.mp4': 'evil.mp4',
            'https://host/%2e%2e/%2e%2e/evil': 'evil',
            'https://host/..\\..\\evil.mp4': 'evil.mp4',
            'https://host/%2e%2e%5c%2e%2e%5cevil.mp4': 'evil.mp4',
        }
        for url, expected in cases.items():
            with self.subTest(url=url):
                self.assertEqual(safe_download_name(url), expected)
                self.assertNotIn('/', safe_download_name(url))
                self.assertNotIn('\\', safe_download_name(url))
                self.assertNotIn('..', safe_download_name(url))

    def test_control_chars_reserved_names_and_long_names_are_sanitized(self):
        self.assertEqual(safe_download_name('https://host/a%00b.mp4'), 'a_b.mp4')
        self.assertEqual(safe_download_name('https://host/CON.mp4'), '_CON.mp4')
        long_name = safe_download_name('https://host/' + 'x' * 300 + '.mp4')
        self.assertLessEqual(len(long_name), 200)
        self.assertTrue(long_name.endswith('.mp4'))

    def test_post_truncation_name_cannot_end_with_dot_or_space(self):
        name = safe_download_name('https://host/' + 'a' * 199 + '.' + 'b' * 20)
        self.assertLessEqual(len(name), 200)
        self.assertFalse(name.endswith(('.', ' ')), repr(name))
        self.assertTrue(name)


class DownloadFetchTests(unittest.TestCase):
    def test_non_http_scheme_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            for url in ('file:///etc/passwd', 'ftp://host/a.mp4', 'javascript:alert(1)',
                        'data:text/plain,x', 'C:/abs.mp4', '//host/a.mp4'):
                with self.subTest(url=url):
                    with self.assertRaises(ValueError):
                        fetch(url, Path(tmp))

    def test_download_is_written_atomically_from_mocked_response(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'clip.mp4'
            with mock.patch('scripts.reverse_shotlist.urllib.request.urlopen',
                            return_value=io.BytesIO(b'payload')):
                dest = fetch('https://host/clip.mp4', Path(tmp))
            self.assertEqual(dest, target.resolve())
            self.assertEqual(target.read_bytes(), b'payload')
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ['clip.mp4'])

    def test_failed_download_leaves_no_partial_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch('scripts.reverse_shotlist.urllib.request.urlopen',
                            side_effect=RuntimeError('network down')):
                with self.assertRaises(RuntimeError):
                    fetch('https://host/clip.mp4', Path(tmp))
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_replace_failure_leaves_no_partial_file_or_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch('scripts.reverse_shotlist.urllib.request.urlopen',
                            return_value=io.BytesIO(b'payload')), mock.patch(
                                'scripts._common.os.replace', side_effect=OSError('replace failed')):
                with self.assertRaises(OSError):
                    fetch('https://host/clip.mp4', Path(tmp))
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_existing_non_empty_cache_is_reused_without_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            cached = Path(tmp) / 'clip.mp4'
            cached.write_bytes(b'cached')
            with mock.patch('scripts.reverse_shotlist.urllib.request.urlopen',
                            side_effect=AssertionError('network should not be called')):
                dest = fetch('https://host/clip.mp4', Path(tmp))
            self.assertEqual(dest, cached.resolve())


if __name__ == '__main__':
    unittest.main()

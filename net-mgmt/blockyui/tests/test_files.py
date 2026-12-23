import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/opnsense/scripts/OPNsense/Blockyui'))
import files as f


class FileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = Path(self.tmp.name)
        self.old = b'# comment\nservers:\n  nas:\n    url: http://example:4000\n'
        for mod, key, value in [(f, 'CONFIG', d/'config.yml'), (f, 'LOG', d/'log'), (f.update, 'LOCK', d/'lock')]:
            p = patch.object(mod, key, value); p.start(); self.addCleanup(p.stop)
        f.CONFIG.write_bytes(self.old)
        self.service = patch.object(f.update, 'service').start(); self.addCleanup(patch.stopall)

    def test_read_exact(self):
        self.assertEqual(f.get_config()['content'].encode(), self.old)
        self.assertEqual(f.CONFIG.read_bytes(), self.old)
        self.service.assert_not_called()

    def test_read_limit(self):
        f.CONFIG.write_bytes(b'x' * (f.CONFIG_LIMIT + 1))
        with self.assertRaises(ValueError): f.get_config()

    def test_lock(self):
        with f.update.locked():
            with self.assertRaises(BlockingIOError): f.clear_log()

    def test_log_tail_and_clear(self):
        f.LOG.write_bytes(b'x' * f.LOG_LIMIT + b'last line\n')
        result = f.get_log(); self.assertTrue(result['truncated']); self.assertTrue(result['content'].endswith('last line\n'))
        with open(f.LOG, 'ab') as stream:
            inode = f.LOG.stat().st_ino
            self.assertEqual(f.clear_log()['status'], 'ok')
            self.assertEqual(f.LOG.stat().st_ino, inode)
            self.assertEqual(f.LOG.stat().st_size, 0)
            stream.write(b'new log\n'); stream.flush()
        self.assertEqual(f.get_log()['content'], 'new log\n'); self.service.assert_not_called()

    def test_missing_log(self):
        self.assertEqual(f.get_log()['content'], '')
        self.assertEqual(f.clear_log()['status'], 'ok')

    def test_reject_symlink(self):
        f.LOG.symlink_to(f.CONFIG)
        with self.assertRaises(OSError): f.clear_log()
        self.assertEqual(f.CONFIG.read_bytes(), self.old)

    def test_reject_hardlink(self):
        os.link(f.CONFIG, f.LOG)
        with self.assertRaises(ValueError): f.clear_log()
        self.assertEqual(f.CONFIG.read_bytes(), self.old)

if __name__ == '__main__': unittest.main()

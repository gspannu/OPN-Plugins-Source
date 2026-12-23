"""Off-target unit tests: no network or real services are used."""
import importlib.util
import hashlib
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / 'src/opnsense/scripts/OPNsense/Blockyui/update.py'
spec = importlib.util.spec_from_file_location('updater', SOURCE)
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)


def elf(payload=b'test'):
    header = bytearray(64)
    header[:6] = b'\x7fELF\x02\x01'
    struct.pack_into('<H', header, 18, 62)
    return bytes(header) + payload


def asset(tag, data):
    return {'tag': tag, 'url': 'https://github.com/' + u.REPO + '/releases/download/' + tag + '/' + u.ASSET,
            'sha256': hashlib.sha256(data).hexdigest(), 'size': len(data)}


class FakeResponse(io.BytesIO):
    def geturl(self):
        return 'https://release-assets.githubusercontent.com/example'


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = Path(self.tmp.name)
        for name, value in [('BIN', d / u.ASSET), ('META', d / 'version.json'),
                            ('LOCK', d / 'lock'), ('JOB', d / 'job.json'), ('CONF', d / 'rc.conf')]:
            p = patch.object(u, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.old = elf(b'old')
        self.new = elf(b'new')
        self.item = asset('v2.4.0', self.new)
        self.state = False
        self.calls = []
        self.fail_new = False
        def service(action):
            self.calls.append(action)
            if action == 'stop':
                self.state = False
            elif action == 'start':
                if self.fail_new and u.BIN.read_bytes() == self.new:
                    raise RuntimeError('simulated start failure')
                self.state = True
        for name, value in [('running', lambda: self.state), ('service', service),
                            ('request', lambda *a, **k: FakeResponse(self.new)),
                            ('time', type('Time', (), {'monotonic': staticmethod(lambda: 0), 'sleep': staticmethod(lambda _: None)}))]:
            p = patch.object(u, name, value)
            p.start()
            self.addCleanup(p.stop)

    def previous(self):
        u.BIN.write_bytes(self.old)
        u.BIN.chmod(0o755)
        u.atomic_json(u.META, {'tag': 'v2.3.0', 'sha256': hashlib.sha256(self.old).hexdigest()})

    def test_initial_disabled_install(self):
        self.assertEqual(u.perform(self.item)['installed'], 'v2.4.0')
        self.assertEqual(u.installed()['installed'], 'v2.4.0')
        self.assertEqual(self.calls, [])

    def test_upgrade_running(self):
        self.previous()
        self.state = True
        u.CONF.write_text('blocky_ui_enable="YES"\n')
        u.perform(self.item)
        self.assertEqual(self.calls, ['stop', 'start'])
        self.assertTrue(self.state)
        self.assertEqual(u.BIN.read_bytes(), self.new)
        self.assertEqual(u.installed()['installed'], 'v2.4.0')

    def test_rollback_start_failure(self):
        self.previous()
        self.state = True
        self.fail_new = True
        u.CONF.write_text('blocky_ui_enable="YES"\n')
        with self.assertRaisesRegex(RuntimeError, 'previous binary restored'):
            u.perform(self.item)
        self.assertTrue(self.state)
        self.assertEqual(u.BIN.read_bytes(), self.old)
        self.assertEqual(u.installed()['installed'], 'v2.3.0')

    def test_bad_checksum_does_not_stop_service(self):
        self.previous()
        self.state = True
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            u.perform(dict(self.item, sha256='0' * 64))
        self.assertTrue(self.state)
        self.assertEqual(self.calls, [])
        self.assertEqual(u.BIN.read_bytes(), self.old)

    def test_downgrade_blocked(self):
        self.previous()
        with self.assertRaisesRegex(ValueError, 'downgrade'):
            u.perform(dict(self.item, tag='v2.2.0'))

    def test_modified_binary_keeps_recorded_version(self):
        self.previous()
        u.BIN.write_bytes(self.new)
        self.assertEqual(u.installed(), {'installed': 'v2.3.0', 'binary_present': True})

    def test_installed_and_check_do_not_hash_or_read_binary(self):
        self.previous()
        original_open = Path.open
        def guarded_open(path, *args, **kwargs):
            if path == u.BIN:
                raise AssertionError('Installed binary must not be opened')
            return original_open(path, *args, **kwargs)
        with patch.object(Path, 'open', guarded_open), \
             patch.object(u.hashlib, 'sha256', side_effect=AssertionError('Unexpected hashing')), \
             patch.object(u, 'latest', return_value=self.item):
            self.assertEqual(u.installed()['installed'], 'v2.3.0')
            self.assertTrue(u.check()['available'])

    def test_missing_or_invalid_metadata_unknown(self):
        self.previous()
        u.META.unlink()
        self.assertEqual(u.installed(), {'installed': None, 'binary_present': True})
        u.atomic_json(u.META, {'tag': 'bad'})
        self.assertIsNone(u.installed()['installed'])

    def test_missing_or_nonexecutable_binary(self):
        self.previous()
        u.BIN.chmod(0o600)
        self.assertEqual(u.installed(), {'installed': None, 'binary_present': True})
        u.BIN.unlink()
        self.assertEqual(u.installed(), {'installed': None, 'binary_present': False})

    def test_metadata_tag_is_authoritative(self):
        self.previous()
        with patch.object(u, 'latest', return_value=self.item):
            u.atomic_json(u.META, {'tag': self.item['tag'], 'sha256': '0' * 64})
            self.assertFalse(u.check()['available'])
            u.atomic_json(u.META, {'tag': 'v2.3.0', 'sha256': self.item['sha256']})
            self.assertTrue(u.check()['available'])

    def test_version_ordering(self):
        self.assertGreater(u.version('v2.10.0'), u.version('v2.9.0'))
        with self.assertRaises(ValueError):
            u.version('v2.4.0-rc1')

    def test_release_filter(self):
        a = {'name': u.ASSET, 'state': 'uploaded', 'browser_download_url': self.item['url'],
             'digest': 'sha256:' + self.item['sha256'], 'size': self.item['size']}
        r = {'tag_name': 'v2.4.0', 'assets': [a]}
        self.assertEqual(u.candidate(r), self.item)
        self.assertIsNone(u.candidate(dict(r, prerelease=True)))
        self.assertIsNone(u.candidate(dict(r, assets=[])))
        with self.assertRaises(ValueError):
            u.candidate(dict(r, assets=[dict(a, digest=None)]))

    def test_lock_contention(self):
        with u.locked():
            with self.assertRaises(BlockingIOError):
                with u.locked():
                    pass

    def test_interrupted_job(self):
        u.atomic_json(u.JOB, {'status': 'running'})
        self.assertEqual(u.job_status()['status'], 'error')


if __name__ == '__main__':
    unittest.main()

#!/usr/local/bin/python3
"""Download and manage only the upstream FreeBSD amd64 release asset."""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request

REPO = 'GabeDuarteM/blocky-ui'
ASSET = 'blocky-ui-freebsd-x64'
API = 'https://api.github.com/repos/' + REPO + '/releases'
BIN = Path('/usr/local/bin') / ASSET
META = Path('/usr/local/etc/blockyui-release.json')
JOB = Path('/var/run/blockyui-update.json')
LOCK = Path('/var/run/blockyui-update.lock')
SERVICE = '/usr/local/opnsense/scripts/OPNsense/Blockyui/service-control.sh'
RC = '/usr/local/etc/rc.d/blocky_ui'
CONF = Path('/usr/local/etc/blocky-ui.rc.conf')
MAX_SIZE = 512 * 1024 * 1024
MAX_SECONDS = 600
TAG = re.compile(r'v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\Z')
SHA = re.compile(r'[0-9a-f]{64}\Z')


def version(tag):
    m = TAG.fullmatch(tag) if isinstance(tag, str) else None
    if not m:
        raise ValueError('Unsupported release version: ' + str(tag))
    return tuple(map(int, m.groups()))


def read_json(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def atomic_json(path, value):
    fd, tmp = tempfile.mkstemp(prefix='.' + path.name + '.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def installed():
    # Trust the recorded release tag; do not read/hash the installed binary.
    # Newly downloaded assets are still verified in download().
    if not BIN.is_file():
        return {'installed': None, 'binary_present': False}
    meta = read_json(META)
    try:
        version(meta.get('tag'))
        if os.access(BIN, os.X_OK):
            return {'installed': meta['tag'], 'binary_present': True}
    except (OSError, ValueError, AttributeError):
        pass
    return {'installed': None, 'binary_present': True}


class HTTPSRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith('https://'):
            raise ValueError('Non-HTTPS redirect refused')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def request(url, api=False):
    headers = {'User-Agent': 'OPNsense-blockyui/1.1'}
    if api:
        headers.update({'Accept': 'application/vnd.github+json',
                        'X-GitHub-Api-Version': '2022-11-28'})
    # Use the system trust store. Never disable certificate verification.
    ctx = ssl.create_default_context()
    opener = urllib.request.build_opener(HTTPSRedirect(), urllib.request.HTTPSHandler(context=ctx))
    return opener.open(urllib.request.Request(url, headers=headers), timeout=25)


def api_json(url):
    with request(url, api=True) as response:
        data = response.read(8 * 1024 * 1024 + 1)
    if len(data) > 8 * 1024 * 1024:
        raise ValueError('GitHub response too large')
    return json.loads(data)


def candidate(release):
    if release.get('draft') or release.get('prerelease'):
        return None
    tag = release.get('tag_name')
    try:
        version(tag)
    except ValueError:
        return None
    assets = [a for a in release.get('assets', []) if a.get('name') == ASSET]
    if not assets:
        return None
    if len(assets) != 1:
        raise ValueError('Ambiguous GitHub release asset')
    asset = assets[0]
    expected_url = 'https://github.com/' + REPO + '/releases/download/' + tag + '/' + ASSET
    digest = asset.get('digest') or ''
    size = asset.get('size')
    if (asset.get('browser_download_url') != expected_url or
            not digest.startswith('sha256:') or not SHA.fullmatch(digest[7:]) or
            type(size) is not int or not 0 < size <= MAX_SIZE or
            asset.get('state') != 'uploaded'):
        raise ValueError('Release asset URL, SHA-256, size or state is invalid; refusing download')
    return {'tag': tag, 'url': expected_url, 'sha256': digest[7:], 'size': size}


def latest():
    release = api_json(API + '/latest')
    result = candidate(release)
    if result:
        return result
    # If the latest release has no FreeBSD x64 asset, look for the newest
    # compatible stable version among the 100 most recent releases.
    releases = api_json(API + '?per_page=100')
    for release in sorted((r for r in releases if not r.get('draft') and
                           not r.get('prerelease') and TAG.fullmatch(r.get('tag_name') or '')),
                          key=lambda r: version(r['tag_name']), reverse=True):
        result = candidate(release)
        if result:
            return result
    raise ValueError('No supported stable FreeBSD x64 release found')


def check():
    current = installed()
    item = latest()
    old = current['installed']
    available = old is None or version(item['tag']) > version(old)
    return dict(current, status='ok', latest=item['tag'], sha256=item['sha256'],
                size=item['size'], available=available)


def download(item, target):
    if shutil.disk_usage(BIN.parent).free < item['size'] + 16 * 1024 * 1024:
        raise RuntimeError('Insufficient free disk space for download')
    h = hashlib.sha256()
    count = 0
    deadline = time.monotonic() + MAX_SECONDS
    with request(item['url']) as response, target.open('xb') as f:
        if not response.geturl().startswith('https://'):
            raise ValueError('Non-HTTPS download redirect')
        while True:
            if time.monotonic() > deadline:
                raise TimeoutError('Download exceeded time limit')
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            count += len(chunk)
            if count > item['size']:
                raise ValueError('Download exceeds expected size')
            h.update(chunk)
            f.write(chunk)
        f.flush()
        os.fsync(f.fileno())
    if count != item['size'] or h.hexdigest() != item['sha256']:
        raise ValueError('Downloaded asset failed size or SHA-256 validation')
    with target.open('rb') as f:
        head = f.read(64)
    if (len(head) < 64 or head[:6] != b'\x7fELF\x02\x01' or
            struct.unpack_from('<H', head, 18)[0] != 62):
        raise ValueError('Downloaded asset is not a 64-bit x86 ELF executable')
    target.chmod(0o755)


def running():
    return subprocess.run([RC, 'onestatus'], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, timeout=15).returncode == 0


def service(action):
    result = subprocess.run([SERVICE, action], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, timeout=60)
    if result.returncode:
        raise RuntimeError('Service ' + action + ' failed: ' + result.stdout.strip()[-500:])


def enabled():
    try:
        return 'blocky_ui_enable="YES"' in CONF.read_text().splitlines()
    except OSError:
        return False


def perform(item):
    current = installed()
    if current['installed'] and version(item['tag']) <= version(current['installed']):
        raise ValueError('Refusing same-version install or downgrade')
    # Work in a private directory on the same filesystem for atomic rename.
    with tempfile.TemporaryDirectory(prefix='.blockyui-update-', dir=BIN.parent) as tmp:
        stage = Path(tmp) / 'new'
        backup = Path(tmp) / 'old'
        download(item, stage)  # Existing service continues running during download.
        was_running = running()
        had_binary = BIN.exists()
        old_meta = read_json(META)
        if had_binary:
            os.link(BIN, backup)
        if was_running:
            service('stop')
        if running():
            raise RuntimeError('Old process is still running; aborting')
        replaced = False
        try:
            os.replace(stage, BIN)
            replaced = True
            if enabled():
                service('start')
                # Additional process-liveness check; not an HTTP readiness probe.
                time.sleep(3)
                if not running():
                    raise RuntimeError('New process exited after startup')
            atomic_json(META, {'tag': item['tag'], 'sha256': item['sha256']})
        except Exception as exc:
            if not replaced:
                if was_running and enabled():
                    service('start')
                raise
            try:
                if running():
                    service('stop')
                if had_binary:
                    os.replace(backup, BIN)
                else:
                    BIN.unlink(missing_ok=True)
                if old_meta:
                    atomic_json(META, old_meta)
                else:
                    META.unlink(missing_ok=True)
                if was_running and enabled():
                    service('start')
            except Exception as rollback_exc:
                # Preserve recovery copy if rollback could not replace the binary.
                if backup.exists():
                    recovery = BIN.with_name(ASSET + '.recovery')
                    os.replace(backup, recovery)
                raise RuntimeError('Update failed: %s; rollback incomplete: %s; check logs and .recovery file' %
                                   (exc, rollback_exc)) from rollback_exc
            raise RuntimeError('Update failed; previous binary restored (if present): ' + str(exc)) from exc
    return {'status': 'ok', 'installed': item['tag'], 'message': 'Blocky-UI installed successfully'}


@contextlib.contextmanager
def locked():
    fd = os.open(LOCK, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield fd
    finally:
        # Closing, not LOCK_UN, allows the worker to retain the inherited lock.
        os.close(fd)


def job_status():
    job = read_json(JOB)
    if job.get('status') == 'running':
        try:
            with locked():
                # Re-read under lock in case the worker completed meanwhile.
                job = read_json(JOB)
                if job.get('status') == 'running':
                    job = {'status': 'error', 'message': 'Update worker was interrupted; inspect installed version and service'}
                    atomic_json(JOB, job)
        except BlockingIOError:
            pass
    return job or {'status': 'idle'}


def queue(tag, digest):
    version(tag)
    if not SHA.fullmatch(digest):
        raise ValueError('Invalid confirmed checksum')
    with locked() as fd:
        atomic_json(JOB, {'status': 'running', 'target': tag})
        try:
            subprocess.Popen([sys.executable, __file__, 'worker', tag, digest, str(fd)],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True,
                             pass_fds=(fd,))
        except Exception as exc:
            atomic_json(JOB, {'status': 'error', 'message': str(exc)})
            raise
    return {'status': 'running', 'target': tag}


def worker(tag, digest, fd):
    # The inherited open descriptor keeps the lock held for the entire update.
    try:
        item = latest()
        if (item['tag'], item['sha256']) != (tag, digest):
            raise ValueError('Release changed since confirmation; check for updates again')
        result = perform(item)
    except Exception as exc:
        result = {'status': 'error', 'message': str(exc)}
    try:
        atomic_json(JOB, result)
    finally:
        os.close(fd)


def main():
    os.umask(0o077)
    action = sys.argv[1]
    if action == 'worker':
        worker(sys.argv[2], sys.argv[3], int(sys.argv[4]))
        return 0
    try:
        if action == 'version':
            result = dict(installed(), status='ok')
        elif action == 'check':
            result = check()
        elif action == 'job':
            result = job_status()
        elif action == 'upgrade':
            result = queue(sys.argv[2], sys.argv[3])
        elif action == 'bootstrap':
            with locked():
                result = (dict(installed(), status='ok') if BIN.exists()
                          else perform(latest()))
        else:
            raise ValueError('Unknown updater command')
    except BlockingIOError:
        result = {'status': 'error', 'message': 'Another update or service operation is in progress'}
    except Exception as exc:
        result = {'status': 'error', 'message': str(exc)}
    print(json.dumps(result))
    # configd script_output needs JSON even on application-level failure.
    return 1 if action == 'bootstrap' and result['status'] == 'error' else 0


if __name__ == '__main__':
    sys.exit(main())

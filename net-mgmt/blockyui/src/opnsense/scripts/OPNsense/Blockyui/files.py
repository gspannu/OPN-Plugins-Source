#!/usr/local/bin/python3
"""Fixed-path config and log operations, invoked only through configd."""
import json
import os
from pathlib import Path
import stat
import sys

import update

CONFIG = Path('/usr/local/bin/blocky-ui.yml')
LOG = Path('/var/log/blocky-ui.log')
CONFIG_LIMIT = 256 * 1024
LOG_LIMIT = 256 * 1024



def open_regular(path, flags):
    fd = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
            raise ValueError('Expected a regular, non-linked file.')
        return fd
    except Exception:
        os.close(fd)
        raise


def read_file(path, limit):
    with os.fdopen(open_regular(path, os.O_RDONLY), 'rb') as f:
        result = f.read(limit + 1)
    if len(result) > limit:
        raise ValueError('File exceeds configuration display size limit.')
    return result


def get_config():
    raw = read_file(CONFIG, CONFIG_LIMIT)
    return {'status': 'ok', 'content': raw.decode('utf-8')}


def get_log():
    try:
        with os.fdopen(open_regular(LOG, os.O_RDONLY), 'rb') as f:
            size = f.seek(0, os.SEEK_END)
            f.seek(max(0, size - LOG_LIMIT))
            raw = f.read(LOG_LIMIT)
    except FileNotFoundError:
        return {'status': 'ok', 'content': '', 'size': 0, 'truncated': False}
    return {'status': 'ok', 'content': raw.decode('utf-8', errors='replace'), 'size': size, 'truncated': size > LOG_LIMIT}


def clear_log():
    with update.locked():
        try:
            fd = open_regular(LOG, os.O_WRONLY)
        except FileNotFoundError:
            return {'status': 'ok', 'message': 'Log is already empty.'}
        try:
            os.ftruncate(fd, 0)
        finally:
            os.close(fd)
    return {'status': 'ok', 'message': 'Log cleared. New entries may appear immediately.'}


def main():
    try:
        args = sys.argv[1:]
        if args == ['config-get']:
            result = get_config()
        elif args == ['log-get']:
            result = get_log()
        elif args == ['log-clear']:
            result = clear_log()
        else:
            raise ValueError('Invalid action.')
    except BlockingIOError:
        result = {'status': 'error', 'message': 'Another service or update operation is in progress. Retry later.'}
    except ValueError as exc:
        # Do not expose file excerpts containing secrets.
        result = {'status': 'error', 'message': str(exc) if type(exc) is ValueError else 'Invalid file content.'}
    except Exception:
        result = {'status': 'error', 'message': 'File operation failed. Check file existence, permissions and service status.'}
    print(json.dumps(result, ensure_ascii=True))


if __name__ == '__main__':
    main()

#!/bin/sh
# Serialize lifecycle operations with binary replacement; do not delete the lock.
if [ "${1:-}" = status ]; then
    exec /usr/local/opnsense/scripts/OPNsense/Blockyui/service-control.sh status
fi
umask 077
exec /usr/bin/lockf -k -t 0 /var/run/blockyui-update.lock /usr/local/opnsense/scripts/OPNsense/Blockyui/service-control.sh "$@"

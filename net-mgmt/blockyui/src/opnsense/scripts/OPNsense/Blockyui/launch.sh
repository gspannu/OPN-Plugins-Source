#!/bin/sh
# If your binary needs different arguments, change only this launcher.
set -eu
umask 077
cd /usr/local/bin
# export BLOCKY_UI_CONFIG=/usr/local/bin/blocky-ui.yml
exec /usr/local/bin/blocky-ui-freebsd-x64

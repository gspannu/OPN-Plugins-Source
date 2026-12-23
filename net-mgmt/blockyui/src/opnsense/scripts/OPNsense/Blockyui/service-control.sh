#!/bin/sh
# Normalize rc(8) service semantics for configd and MVC.
set -u
rc=/usr/local/etc/rc.d/blocky_ui
running() { "$rc" onestatus >/dev/null 2>&1; }
start_service() {
    if ! grep -qx 'blocky_ui_enable="YES"' /usr/local/etc/blocky-ui.rc.conf 2>/dev/null; then
        echo 'Blocky-UI is disabled.' >&2
        return 1
    fi
    if running; then return 0; fi
    "$rc" start || return 1
    # daemon(8) forks before the application has completed startup.
    sleep 2
    if ! running; then
        echo 'Blocky-UI exited during startup; see /var/log/blocky-ui.log.' >&2
        return 1
    fi
}
stop_service() {
    if running; then
        "$rc" onestop || return 1
    fi
    if running; then return 1; fi
    return 0
}
case "${1:-}" in
    start) start_service ;;
    stop) stop_service ;;
    restart) stop_service && start_service ;;
    status)
        if running; then
            echo 'blocky_ui is running'
        else
            echo 'blocky_ui is not running'
        fi
        ;;
    *) echo 'Usage: service.sh start|stop|restart|status' >&2; exit 64 ;;
esac

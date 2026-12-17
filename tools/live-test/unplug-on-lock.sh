#!/usr/bin/env bash
# Wait until the screen locks, then stop the virtual monitor started with
# `vmon.py --pidfile PIDFILE` (an unplug while PaperWM is disabled).
#
#   unplug-on-lock.sh PIDFILE [DELAY_SECONDS]
set -euo pipefail
pidfile=${1:?usage: unplug-on-lock.sh PIDFILE [DELAY]}
delay=${2:-3}

locked() {
    gdbus call --session --dest org.gnome.ScreenSaver --object-path /org/gnome/ScreenSaver \
        --method org.gnome.ScreenSaver.GetActive 2>/dev/null | grep -q true
}

for _ in $(seq 1 1200); do
    if locked; then
        sleep "$delay"
        kill "$(cat "$pidfile")"
        echo "unplugged at $(date +%T)"
        exit 0
    fi
    sleep 0.5
done
echo "timed out waiting for the lock screen" >&2
exit 1

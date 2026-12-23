#!/bin/bash
touch /run/zynsimple-dj.ziel
# Mixxx genau so beenden wie auf dem Gerät: mixxx_quit aus dj/zynsimple-dj
if pgrep -x mixxx >/dev/null; then
  HIER="$(cd "$(dirname "$0")/../.." && pwd)"; DATEN=/zynthian/zynthian-my-data/dj
  eval "$(sed -n '/^mixxx_quit() {/,/^}/p' "$HIER/dj/zynsimple-dj")"
  A=$(date +%s%N); mixxx_quit; echo "Mixxx beendet nach $(( ($(date +%s%N) - A) / 1000000 )) ms"
fi
pkill -f dj-sitzung.sh; pkill -f "zynsimple/dj/dj-|/dj/dj-(helfer|hud|knopf|menue|web|splash)"; pkill -x mixxx; sleep 1; pkill -9 -x mixxx
[ -f /tmp/zsecht/pids ] && kill $(cat /tmp/zsecht/pids) 2>/dev/null
rm -f /run/zynsimple-dj.ziel /tmp/zynsimple-dj-*.sock /tmp/zsecht/mx-* /tmp/zsecht/hf-* /tmp/zsecht/t-*
true

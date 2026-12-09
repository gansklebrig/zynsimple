#!/bin/bash
# ZynSimple: die Zynthian-Oberfläche zügig und sicher beenden (ersetzt per Drop-in das zynthian_stop.sh).
#
# Zynthians eigenes Skript bittet die Oberfläche zu gehen und wartet dann OHNE Ende. Bleibt sie hängen
# (kam laut Diagnose bei jedem dritten Wechsel vor), vergehen 20 s bis systemd eingreift und weitere 20 s,
# bis es sie abschießt – 40 s Wartezeit bei jedem Wechsel ins DJ-Pult, zu Barden Beats, zur Tekk-Maschine …
#
# Hier: bitten (dabei sichert der Zynthian den Stand), 8 s Zeit geben, dann beenden, notfalls abschießen.
pids() { pgrep -f zynthian_main.py; }
lebt() { [ -n "$(pids)" ]; }
warte() {  # $1 = Sekunden (nach der Uhr – pgrep je Runde kostete auf dem Pi ~40 ms, aus „8 s“ wurden 11–12 s); 0 = sie ist weg
  local ende=$(( $(date +%s%N) + $1 * 1000000000 ))
  while [ "$(date +%s%N)" -lt "$ende" ]; do lebt || return 0; sleep 0.1; done
  ! lebt
}
#
# Jedes Beenden steht mit Dauer und Art in $ZS_STOPP_LOG (im Arbeitsspeicher): der Dauertest zeigt es beim DJ-Start
# („vorige App beenden 7,7 s“ kam im Dauertest 8.12.2026 sehr oft – ging sie selbst, oder half erst TERM/KILL?).
# Endet sie durch ihre eigene Notbremse (zynsimple/__init__.py), steht davor eine Zeile „NOTBREMSE“ von ihr selbst.
STOPP_LOG="${ZS_STOPP_LOG:-/run/zynsimple-stopp.log}"
T0=$(date +%s.%N)
notiz() {  # $1 = Art (selbst · term · kill)
  local d; d=$(awk -v a="$T0" -v b="$(date +%s.%N)" 'BEGIN{printf "%.2f", b-a}')
  echo "$(date '+%F %T') STOPP $1 $d $(date +%s.%N)" >> "$STOPP_LOG" 2>/dev/null
  [ -f "$STOPP_LOG" ] && [ "$(wc -l < "$STOPP_LOG" 2>/dev/null)" -gt 400 ] && tail -n 200 "$STOPP_LOG" > "$STOPP_LOG.neu" 2>/dev/null \
    && mv -f "$STOPP_LOG.neu" "$STOPP_LOG" 2>/dev/null
  return 0
}
lebt || exit 0
OSC=/zynthian/venv/bin/send_osc
[ -x "$OSC" ] || OSC=$(command -v send_osc 2>/dev/null)
[ -n "$OSC" ] && "$OSC" 1370 /CUIA/EXIT_UI 2>/dev/null
warte "${ZS_STOPP_WARTEN:-8}" && { notiz selbst; exit 0; }
echo "ZynSimple: Zynthian-Oberfläche reagiert nicht aufs Beenden – wird beendet"
for p in $(pids); do kill -TERM "$p" 2>/dev/null; done
warte 3 && { notiz term; exit 0; }
echo "ZynSimple: Zynthian-Oberfläche hängt – wird abgeschossen (der Stand wurde zuletzt automatisch gesichert)"
for p in $(pids); do kill -KILL "$p" 2>/dev/null; done
notiz kill
exit 0

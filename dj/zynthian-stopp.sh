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
warte() {  # $1 = Sekunden; 0 = sie ist weg
  local i
  for i in $(seq 1 $(( $1 * 10 ))); do lebt || return 0; sleep 0.1; done
  return 1
}
lebt || exit 0
OSC=/zynthian/venv/bin/send_osc
[ -x "$OSC" ] || OSC=$(command -v send_osc 2>/dev/null)
[ -n "$OSC" ] && "$OSC" 1370 /CUIA/EXIT_UI 2>/dev/null
warte "${ZS_STOPP_WARTEN:-8}" && exit 0
echo "ZynSimple: Zynthian-Oberfläche reagiert nicht aufs Beenden – wird beendet"
for p in $(pids); do kill -TERM "$p" 2>/dev/null; done
warte 3 && exit 0
echo "ZynSimple: Zynthian-Oberfläche hängt – wird abgeschossen (der Stand wurde zuletzt automatisch gesichert)"
for p in $(pids); do kill -KILL "$p" 2>/dev/null; done
exit 0

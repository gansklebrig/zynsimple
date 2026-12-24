#!/bin/bash
# ZynSimple: die Zynthian-Oberfläche zügig und sicher beenden (ersetzt per Drop-in das zynthian_stop.sh).
#
# Zynthians eigenes Skript bittet die Oberfläche zu gehen und wartet dann OHNE Ende. Bleibt sie hängen
# (kam laut Diagnose bei jedem dritten Wechsel vor), vergehen 20 s bis systemd eingreift und weitere 20 s,
# bis es sie abschießt – 40 s Wartezeit bei jedem Wechsel ins DJ-Pult, zu Barden Beats, zur Tekk-Maschine …
#
# Hier: bitten (dabei sichert der Zynthian den Stand), 8 s Zeit geben, dann beenden, notfalls abschießen. Nimmt sie die Bitte
# gar nicht erst an, geht es nach 4 s weiter.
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
ANGENOMMEN="${ZS_ENDE_ANGENOMMEN:-/run/zynsimple-ende-angenommen}"
rm -f "$ANGENOMMEN" 2>/dev/null
bitten() { [ -n "$OSC" ] && "$OSC" 1370 /CUIA/EXIT_UI 2>/dev/null; }
WARTEN="${ZS_STOPP_WARTEN:-8}"
# Hat sie die Bitte angenommen (zynsimple/__init__.py exit_ui legt $ANGENOMMEN an), sichert sie gerade – dann volle Zeit geben.
# Kommt 4 s lang kein Zeichen, steht sie schon vorher: nochmal bitten hilft selten, 8 s warten nie (Dauertest 22.–24.12.2026:
# 8× „abgeschossen nach 11,3 s“, 5× „erst nach TERM“). Vorher festhalten, wo sie steht (SIGUSR2 → absturz-stapel.log).
bitten
if warte "$(( WARTEN < 2 ? WARTEN : 2 ))"; then notiz selbst; exit 0; fi
if [ ! -f "$ANGENOMMEN" ] && [ "$WARTEN" -gt 2 ]; then
  bitten
  warte 2 && { notiz selbst; exit 0; }
fi
if [ -f "$ANGENOMMEN" ]; then
  warte "$(( WARTEN > 2 ? WARTEN - 2 : 1 ))" && { notiz selbst; exit 0; }
else
  STAPEL="${ZS_ABSTURZ_LOG:-/zynthian/zynthian-my-data/zynsimple/absturz-stapel.log}"
  if [ -f "$STAPEL" ] && grep -q "faulthandler.register" "$(dirname "$0")/../zynsimple/__init__.py" 2>/dev/null; then
    echo "=== Beenden nicht angenommen $(date '+%F %T') – wo die Oberfläche steht ===" >> "$STAPEL"
    for p in $(pids); do
      # nur, wenn sie das Signal wirklich abfängt (Bit 12 = SIGUSR2 in SigCgt) – sonst würde es sie beenden
      S=$(awk '/^SigCgt/{print $2}' "/proc/$p/status" 2>/dev/null)
      [ -n "$S" ] && [ $(( 0x${S: -8} >> 11 & 1 )) = 1 ] && kill -USR2 "$p" 2>/dev/null
    done
    sleep 0.2
  fi
fi
echo "ZynSimple: Zynthian-Oberfläche reagiert nicht aufs Beenden – wird beendet"
for p in $(pids); do kill -TERM "$p" 2>/dev/null; done
warte 2 && { notiz term; exit 0; }
echo "ZynSimple: Zynthian-Oberfläche hängt – wird abgeschossen (der Stand wurde zuletzt automatisch gesichert)"
for p in $(pids); do kill -KILL "$p" 2>/dev/null; done
notiz kill
exit 0

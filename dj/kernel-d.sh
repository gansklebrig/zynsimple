#!/bin/bash
# ZynSimple-Wache: meldet der Kernel „task … blocked for more than N seconds“, steht dazu nur der Name des Prozesses im
# Protokoll – nicht, WER ihn gestartet hat und worauf ALLE gerade warten. Wache 9.12.2026 17:00–17:05: „task sync blocked
# for more than 241 seconds“, Last 6–7 bei kaum Rechenzeit (Prozesse im Zustand D, warten auf die Karte) – woher das sync
# kam (Update, USB-Stick, Sicherung?) und was sonst wartete, stand nirgends.
#
# Aufruf (nur bei einer solchen Kernel-Meldung, kostet sonst nichts): kernel-d.sh "<Kernel-Zeile>"
# Ausgabe: Zeilen „KERNEL-D …“ (gehören im Dauertest-Bericht zur Messzeile davor)
#   - jeder Prozess im Zustand D (wartet ununterbrechbar): PID, Eltern-PID, seit wann, worauf (wchan), Befehl
#   - Eltern-Kette des gemeldeten Prozesses (wer hat das sync gestartet?)
#   - noch nicht geschriebene Daten (Dirty/Writeback) und der IO-Druck
# Umstellbar (Tests): ZS_PROC (statt /proc)
PROC="${ZS_PROC:-/proc}"
Z="$1"
PID=$(echo "$Z" | sed -n 's/.*task [^ ]*:\([0-9][0-9]*\) blocked.*/\1/p')
N=0
for d in "$PROC"/[0-9]*; do
  [ -r "$d/stat" ] || continue
  st=$(sed 's/^[0-9]* (.*) //' "$d/stat" 2>/dev/null | cut -d' ' -f1)
  [ "$st" = D ] || continue
  N=$((N + 1)); [ "$N" -gt 12 ] && break
  p=${d##*/}
  pp=$(sed 's/^[0-9]* (.*) //' "$d/stat" 2>/dev/null | cut -d' ' -f2)
  w=$(cat "$d/wchan" 2>/dev/null)
  c=$(tr '\0' ' ' < "$d/cmdline" 2>/dev/null | cut -c1-140)
  [ -n "$c" ] || c="[$(cat "$d/comm" 2>/dev/null)]"
  echo "KERNEL-D wartet: PID $p (Eltern $pp) wartet in ${w:-?} · $c"
done
[ "$N" = 0 ] && echo "KERNEL-D wartet: gerade kein Prozess im Zustand D (schon vorbei)"
if [ -n "$PID" ]; then
  k=""; p=$PID
  for _ in 1 2 3 4; do
    [ -r "$PROC/$p/stat" ] || break
    pp=$(sed 's/^[0-9]* (.*) //' "$PROC/$p/stat" 2>/dev/null | cut -d' ' -f2)
    [ -n "$pp" ] && [ "$pp" != 0 ] && [ "$pp" != 1 ] || break
    c=$(tr "\0" " " < "$PROC/$pp/cmdline" 2>/dev/null | sed "s/ *$//" | cut -c1-120)
    k="$k ← $pp ${c:-?}"; p=$pp
  done
  echo "KERNEL-D gestartet von: $PID${k:- (Eltern nicht lesbar oder schon beendet)}"
fi
M=$(grep -E '^(Dirty|Writeback):' "$PROC/meminfo" 2>/dev/null | tr -s ' ' | tr '\n' ' ')
IO=$(head -1 "$PROC/pressure/io" 2>/dev/null)
echo "KERNEL-D Karte: noch zu schreiben ${M:-?}· IO-Druck ${IO:-?}"
exit 0

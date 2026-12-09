#!/bin/bash
# Wache: bei „task … blocked for more than … seconds“ schreibt dj/kernel-d.sh, wer im Zustand D wartet, wer den
# gemeldeten Prozess gestartet hat und wie viel noch auf die Karte muss (Wache 9.12.2026: sync hing 4 min, Ursache offen).
cd "$(dirname "$0")/.." || exit 1
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
FEHLER=0
soll() { if [ "$1" = 0 ]; then echo "✓ $2"; else echo "✗ $2   $3"; FEHLER=$((FEHLER + 1)); fi; }
prozess() {  # $1 PID $2 Zustand $3 Eltern $4 wchan $5 Befehl
  mkdir -p "$T/$1"
  echo "$1 (${5%% *}) $2 $3 1 1 0 0" > "$T/$1/stat"
  printf '%s' "$4" > "$T/$1/wchan"
  printf '%s' "$5" | tr ' ' '\0' > "$T/$1/cmdline"
}
prozess 500 S 1 do_wait "python3 /usr/local/bin/imres_update.py"
prozess 777 S 500 do_wait "/bin/bash /zynthian/zynthian-my-data/imres/seite/zynthian/imres-modus aktualisieren"
prozess 1709 D 777 jbd2_log_wait_commit "sync"
prozess 1800 D 2 io_schedule "[kworker/u8:2+flush-179:0]"
prozess 1900 R 1 0 "python3 zynthian_main.py"
printf 'MemTotal: 8000000 kB\nDirty:          412345 kB\nWriteback:        8000 kB\n' > "$T/meminfo"
mkdir -p "$T/pressure"; echo "some avg10=88.10 avg60=70.00 avg300=30.00 total=1" > "$T/pressure/io"
A=$(ZS_PROC="$T" bash dj/kernel-d.sh "[Wed Dec  9 17:02:41 2026] INFO: task sync:1709 blocked for more than 120 seconds.")
echo "$A" | sed 's/^/     /'
echo "$A" | grep -q "^KERNEL-D wartet: PID 1709 (Eltern 777) wartet in jbd2_log_wait_commit · sync"; soll $? "wartender Prozess mit Eltern und worauf er wartet"
echo "$A" | grep -q "^KERNEL-D wartet: PID 1800 "; soll $? "auch andere wartende Prozesse (Kernel-Schreiber)"
! echo "$A" | grep -q "PID 1900"; soll $? "laufende Prozesse nicht"
echo "$A" | grep -q "^KERNEL-D gestartet von: 1709 ← 777 /bin/bash .*imres-modus aktualisieren ← 500 python3 /usr/local/bin/imres_update.py"
soll $? "Eltern-Kette des gemeldeten Prozesses (wer startete das sync)" "$(echo "$A" | grep gestartet)"
echo "$A" | grep -q "^KERNEL-D Karte: noch zu schreiben Dirty: 412345 kB Writeback: 8000 kB · IO-Druck some avg10=88.10"; soll $? "Dirty/Writeback und IO-Druck"
[ "$(echo "$A" | grep -vc '^KERNEL-D ')" = 0 ]; soll $? "jede Zeile beginnt mit KERNEL-D (gehört im Bericht zur Messzeile davor)"
B=$(ZS_PROC="$T/leer" bash dj/kernel-d.sh "irgendwas"); R=$?
[ "$R" = 0 ] && echo "$B" | grep -q "kein Prozess im Zustand D"; soll $? "ohne /proc-Einträge: ruhig, Rückgabe 0"
grep -q 'blocked for more"\*) bash "$(dirname "$0")/kernel-d.sh"' dj/zynsimple-wache.sh; soll $? "die Wache ruft es bei der Kernel-Meldung auf"
[ "$FEHLER" = 0 ] && echo "alles gut" || echo "$FEHLER Problem(e)"
exit $FEHLER

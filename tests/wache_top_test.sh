#!/bin/bash
# Prüft top_text aus dj/zynsimple-wache.sh: Skriptname und Dienst stehen bei jedem Prozess dabei,
# damit ein kurzlebiger Helfer („python3 90 % 220 MB“ alle 20 s) im Protokoll einen Namen hat.
set -u
HIER="$(cd "$(dirname "$0")/.." && pwd)"
eval "$(sed -n '/^top_text() {/,/^}/p' "$HIER/dj/zynsimple-wache.sh")"
fehler=0
pruef() { if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FEHLER $1"; echo "   ist:  $2"; echo "   soll: $3"; fehler=$((fehler + 1)); fi; }

ist=$(printf ' 90.1 225280 zynsimple-zentrale.service python3 /usr/bin/python3 /z/dj/zentrale.py --x\n 12.0 150000 tekk-maschine.service python3 /usr/bin/python3 -u /a/tekk.py\n  5.0 130000 - jackd jackd -P70 -R\n' | top_text)
pruef "Skript und Dienst" "$ist" "python3(zentrale.py)@zynsimple-zentrale 90.1% 220MB | python3(tekk.py)@tekk-maschine 12.0% 146MB | jackd 5.0% 126MB | "
ist=$(printf ' 3.0 9000 session-2.scope Xorg /usr/lib/xorg/Xorg :0\n' | top_text)
pruef "Sitzungen ohne Dienstnamen" "$ist" "Xorg 3.0% 8MB | "
ist=$(printf ' 50.0 20480 zynsimple-wache.service bash /bin/bash /z/dj/zynsimple-wache.sh\n' | top_text)
pruef "Shell-Skripte" "$ist" "bash(zynsimple-wache.sh)@zynsimple-wache 50.0% 20MB | "
# Zähe Speicherkarte: mittlere Schreib-/Flush-Dauer aus zwei Ständen von /proc/diskstats, erst ab 150 ms
eval "$(sed -n '/^io_stau() {/,/^}/p' "$HIER/dj/zynsimple-wache.sh")"
IO_T=$(mktemp -d); IO_DATEI="$IO_T/io"; IO_STAND="$IO_T/stand"
stand() { printf ' 7 0 loop0 1 0 1 1 9 0 9 99999 0 1 1 0 0 0 0 9 99999\n 179 0 mmcblk0 500 0 900 80 %s 0 900 %s 0 70 70 0 0 0 0 %s %s\n' "$@" > "$IO_DATEI"; }
stand 100 1000 10 100; pruef "erster Stand: nichts" "$(io_stau)" ""
stand 200 3000 20 300; pruef "20 ms je Schreibvorgang: nichts" "$(io_stau)" ""
stand 212 14520 21 310; pruef "960 ms je Schreibvorgang" "$(io_stau)" " karte_zaeh=960ms/12"
stand 222 14530 25 4310; pruef "langsam erst beim Flush" "$(io_stau)" " karte_zaeh=1000ms/4"
stand 222 14530 25 4310; pruef "nichts geschrieben: nichts" "$(io_stau)" ""
printf ' 179 0 mmcblk0 500 0 900 80 300 0 900 90000 0 70 70\n' > "$IO_DATEI"; pruef "alter Kernel ohne Flush-Spalten" "$(io_stau)" " karte_zaeh=967ms/78"
IO_DATEI="$IO_T/fehlt"; pruef "keine Datei: nichts" "$(io_stau)" ""
rm -rf "$IO_T"
# Update-Prüfung während des Dauertests nur jede Minute
grep -q 'dt=""; for f in /run/zynsimple-dauertest.laeuft' "$HIER/dj/zynsimple-wache.sh" \
  && echo "ok   Update-Prüfung im Dauertest gedrosselt" || { echo "FEHLER Drossel fehlt"; fehler=$((fehler + 1)); }
bash -n "$HIER/dj/zynsimple-wache.sh" || fehler=$((fehler + 1))

# Webconf im Dauer-Neustart erkennen: 4 PID-Wechsel in 3 min → anhalten; eine ruhige Webconf bleibt in Ruhe
eval "$(sed -n '/^webconf_pruefen() {/,/^}/p' "$HIER/dj/zynsimple-wache.sh")"
WC_PID=""; WC_WECHSEL=""
r=""; for i in 1 2 3 4 5 6 7 8 9 10; do webconf_pruefen 100 $((1000 + i * 10)) && r=stopp; done
pruef "ruhige Webconf bleibt" "${r:-weiter}" "weiter"
WC_PID=""; WC_WECHSEL=""; r=""; n=0
for i in 1 2 3 4 5; do n=$((n + 1)); if webconf_pruefen $((200 + i)) $((2000 + i * 15)); then r="stopp nach $n"; break; fi; done
pruef "Dauer-Neustart wird erkannt" "$r" "stopp nach 5"
WC_PID=""; WC_WECHSEL=""; r=""
for i in 1 2 3 4 5 6; do webconf_pruefen $((300 + i)) $((3000 + i * 100)) && r=stopp; done
pruef "seltene Neustarts (alle 100 s) lösen nichts aus" "${r:-weiter}" "weiter"
WC_PID=""; WC_WECHSEL=""; r=""
for i in 1 2 3; do webconf_pruefen "" $((4000 + i * 10)) && r=stopp; done
pruef "keine Webconf: nichts" "${r:-weiter}" "weiter"

# Rechenzeit JETZT statt Schnitt seit Prozessstart (Dauertest 7.12.2026: „zynsimple-stems 103%“, obwohl die Stems
# pausierten). Attrappe /proc: Stems hat früher viel gerechnet und steht jetzt, Tekk rechnet jetzt, ein Helfer ist neu.
eval "$(sed -n '/^top_jetzt() {/,/^}/p' "$HIER/dj/zynsimple-wache.sh")"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
CPU_STAND="$T/stand"; CPU_PROC="$T/proc"
stat_zeile() {   # pid comm utime stime starttime → /proc/<pid>/stat (Felder wie im Kernel; comm mit Leerzeichen/Klammer)
  mkdir -p "$CPU_PROC/$1"
  echo "$1 ($2) S 1 1 1 0 -1 4194304 100 0 0 0 $3 $4 0 0 20 0 3 0 $5 1000 500 18446744073709551615" > "$CPU_PROC/$1/stat"
}
mkdir -p "$CPU_PROC"
echo "1000.00 3000.00" > "$CPU_PROC/uptime"
stat_zeile 400 "python" 300000 1000 1000          # Stems: 3000 s Rechenzeit seit Start (Schnitt hoch)
stat_zeile 500 "python3" 100 10 90000              # Tekk
stat_zeile 600 "Web Content (x)" 5 5 95000         # Name mit Leerzeichen und Klammer
ps() {   # Attrappe: ps -o pid=,rss=,unit=,comm=,args= -p LISTE
  local p
  for p in $(echo "${@: -1}" | tr , ' '); do
    case $p in
      400) echo "  400 1688576 zynsimple-stems.service python /usr/bin/python /z/dj/stems.py" ;;
      500) echo "  500 170000 tekk-maschine.service python3 /usr/bin/python3 /a/maschine.py" ;;
      600) echo "  600 4000 - Web /x" ;;
      700) echo "  700 50000 zynsimple-analyse.service python3 /usr/bin/python3 /z/dj/analyse-arbeiter.py" ;;
    esac
  done
}
ist=$(top_jetzt)
pruef "erste Messung: nichts (dann Rückfall auf ps)" "$ist" ""
pruef "Stand gemerkt" "$(grep -c . "$CPU_STAND")" "4"
echo "1010.00 3000.00" > "$CPU_PROC/uptime"           # 10 s später
stat_zeile 400 "python" 300000 1000 1000          # Stems: steht
stat_zeile 500 "python3" 400 10 90000              # Tekk: 300 Ticks in 10 s = 30 %
stat_zeile 600 "Web Content (x)" 15 5 95000        # 10 Ticks = 1 %
stat_zeile 700 "python3" 800 0 100500              # neu gestartet (1005 s), 800 Ticks = 80 %
ist=$(top_jetzt | top_text)
pruef "Rechenzeit der letzten 10 s, neue Prozesse zählen, Pausierte nicht" "$ist" \
  "python3(analyse-arbeiter.py)@zynsimple-analyse 80.0% 48MB | python3(maschine.py)@tekk-maschine 30.0% 166MB | Web 1.0% 3MB | "
case "$ist" in *stems*) echo "FEHLER pausierte Stems stehen noch oben"; fehler=$((fehler + 1)) ;; *) echo "ok   pausierte Stems nicht mehr oben" ;; esac
rm -rf "$CPU_PROC/700"                                # Prozess weg: kein Fehler
echo "1020.00 3000.00" > "$CPU_PROC/uptime"
ist=$(top_jetzt | top_text)
pruef "verschwundener Prozess stört nicht" "$ist" ""
unset -f ps
grep -q 'TOP=$(top_jetzt | top_text)' "$HIER/dj/zynsimple-wache.sh" \
  && echo "ok   Schleife nimmt die Rechenzeit JETZT" || { echo "FEHLER Schleife nimmt noch den Schnitt seit Start"; fehler=$((fehler + 1)); }

[ "$fehler" -eq 0 ] && echo "Wache-Test: alles in Ordnung" || echo "$fehler Fehler"
exit "$fehler"

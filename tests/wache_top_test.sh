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

[ "$fehler" -eq 0 ] && echo "Wache-Test: alles in Ordnung" || echo "$fehler Fehler"
exit "$fehler"

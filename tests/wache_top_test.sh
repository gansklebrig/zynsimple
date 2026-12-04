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

[ "$fehler" -eq 0 ] && echo "Wache-Test: alles in Ordnung" || echo "$fehler Fehler"
exit "$fehler"

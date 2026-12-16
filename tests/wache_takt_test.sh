#!/bin/bash
# Prüft, dass die Wache ihren eigenen Takt hält und sagt, was los war (dj/zynsimple-wache.sh):
#  • nebenher: Prüfungen, die Python starten (Update-Rückfall, Rettung), halten die Mess-Schleife nicht mehr auf
#    (15.12.2026, Update 11.68 → 11.71: eine Runde 46 s, die nächste 51 s statt 10 s – genau bei Last 9,99 fehlten
#    die Messwerte), laufen mit kleiner Priorität und höchstens einmal gleichzeitig.
#  • takt_text: zu spät gemessen (überlastet) bzw. Uhr gestellt → eigene Zeile im Protokoll.
#  • update_lage: läuft gerade eine Installation oder eine Update-Probe, steht das in jeder Messzeile.
# Aufruf (im Repo): bash tests/wache_takt_test.sh   → Rückgabe 1, wenn etwas schiefging
set -u
HIER="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fehler=0
pruef() { if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FEHLER $1"; echo "   ist:  $2"; echo "   soll: $3"; fehler=$((fehler + 1)); fi; }
enthaelt() { case "$2" in *"$3"*) echo "ok   $1" ;; *) echo "FEHLER $1"; echo "   in: $2"; echo "   fehlt: $3"; fehler=$((fehler + 1)) ;; esac; }
nicht_drin() { case "$2" in *"$3"*) echo "FEHLER $1"; echo "   in: $2"; echo "   darf nicht: $3"; fehler=$((fehler + 1)) ;; *) echo "ok   $1" ;; esac; }

LOG="$T/wache.log"; : > "$LOG"
SPERREN="$T"
PROBE="$T/update-probe.json"
export ZS_INST_MERKER="$T/installation"
eval "$(sed -n '/^merker_gilt() {/,/^}/p' "$HIER/dj/zynsimple-wache.sh")"
eval "$(sed -n '/^nebenher() {/,/^}/p' "$HIER/dj/zynsimple-wache.sh")"
eval "$(sed -n '/^update_lage() {/,/^}/p' "$HIER/dj/zynsimple-wache.sh")"
eval "$(sed -n '/^takt_text() {/,/^}/p' "$HIER/dj/zynsimple-wache.sh")"

# --- nebenher: hält die Schleife nicht auf -------------------------------------------------------------------
cat > "$T/lahm.py" <<'P'
import sys, time
time.sleep(3)
print("fertig nach 3 s")
P
start=$(date +%s)
nebenher probe 40 "PROBE " "$T/lahm.py"
dauer=$(( $(date +%s) - start ))
pruef "nebenher wartet nicht auf das Skript" "$([ "$dauer" -le 1 ] && echo schnell || echo "brauchte ${dauer}s")" "schnell"
pruef "Sperrdatei ist da, solange es läuft" "$([ -e "$T/zynsimple-wache-probe.laeuft" ] && echo da || echo fehlt)" "da"
# zweiter Anlauf, während der erste noch läuft: darf nichts starten
nebenher probe 40 "PROBE " "$T/lahm.py"
sleep 5
pruef "Ausgabe landet im Protokoll" "$(grep -c 'PROBE fertig nach 3 s' "$LOG")" "1"
pruef "Sperrdatei danach weg" "$([ -e "$T/zynsimple-wache-probe.laeuft" ] && echo da || echo weg)" "weg"

# Zeilen mit eigenem Datum werden nicht doppelt gestempelt (update_rueckfall.py notiert mit Datum)
cat > "$T/notiz.py" <<'P'
print("2026-12-15 23:35:51 GESUND Update 11.68 → 11.71: Oberfläche schlägt seit 64 s")
P
: > "$LOG"
nebenher rueckfall 40 "UPDATE " "$T/notiz.py"
sleep 2
z=$(grep "UPDATE" "$LOG")
enthaelt "Rückfall-Zeile im Protokoll" "$z" "UPDATE GESUND Update 11.68"
nicht_drin "kein doppeltes Datum" "$z" "UPDATE 2026-12-15"

# kleine Priorität: nice und ionice stehen im Aufruf
enthaelt "nebenher läuft mit kleiner Priorität" "$(sed -n '/^nebenher() {/,/^}/p' "$HIER/dj/zynsimple-wache.sh")" "nice -n 10 ionice -c 3"
# und die Schleife startet die beiden Prüfungen wirklich nebenher (nicht mehr mit $(timeout …))
enthaelt "Update-Rückfall nebenher" "$(cat "$HIER/dj/zynsimple-wache.sh")" 'nebenher rueckfall 40 "UPDATE "'
enthaelt "Rettung nebenher" "$(cat "$HIER/dj/zynsimple-wache.sh")" 'nebenher rettung 60 ""'
nicht_drin "kein Python mehr in der Mess-Schleife (Rückfall)" "$(cat "$HIER/dj/zynsimple-wache.sh")" 'r=$(timeout 40 /usr/bin/python3'
nicht_drin "kein Python mehr in der Mess-Schleife (Rettung)" "$(cat "$HIER/dj/zynsimple-wache.sh")" 'timeout 60 /usr/bin/python3 "$HIER/rettung.py"'

# --- takt_text ------------------------------------------------------------------------------------------------
pruef "10 s: kein Hinweis" "$(takt_text 10 '1.00 1.00 1.00' '')" ""
pruef "11 s: kein Hinweis" "$(takt_text 11 '1.00 1.00 1.00' '')" ""
enthaelt "46 s: zu spät" "$(takt_text 46 '5.03 3.08 1.77' ' update=Installation')" "WACHE spät: 46 s statt 10 s"
enthaelt "46 s: Last steht dabei" "$(takt_text 46 '5.03 3.08 1.77' ' update=Installation')" "last=5.03 3.08 1.77"
enthaelt "46 s: Update steht dabei" "$(takt_text 46 '5.03 3.08 1.77' ' update=Installation')" "update=Installation"
enthaelt "Uhr vorgestellt (15.12.: 2 Tage)" "$(takt_text 219906 '1.12 0.30 0.10' '')" "ZEIT gestellt"
enthaelt "Uhr zurückgestellt" "$(takt_text -4000 '1.00 1.00 1.00' '')" "ZEIT gestellt"
pruef "kleine Uhr-Korrektur ist kein Sprung" "$(takt_text -5 '1.00 1.00 1.00' '')" ""

# --- update_lage ----------------------------------------------------------------------------------------------
pruef "nichts läuft" "$(update_lage)" ""
echo "$(( $(date +%s) + 600 )) 123 zynsimple" > "$ZS_INST_MERKER"
pruef "Installation läuft" "$(update_lage)" " update=Installation"
echo '{"neu": "11.71"}' > "$PROBE"
pruef "Installation und Probe" "$(update_lage)" " update=Installation+Probe"
echo "$(( $(date +%s) - 10 )) 123 zynsimple" > "$ZS_INST_MERKER"      # abgelaufener Merker zählt nicht
pruef "nur Probe" "$(update_lage)" " update=Probe"
rm -f "$PROBE" "$ZS_INST_MERKER"
pruef "wieder nichts" "$(update_lage)" ""

bash -n "$HIER/dj/zynsimple-wache.sh" || fehler=$((fehler + 1))
[ "$fehler" = 0 ] && echo "Alles in Ordnung." || echo "$fehler Fehler."
exit $([ "$fehler" = 0 ] && echo 0 || echo 1)

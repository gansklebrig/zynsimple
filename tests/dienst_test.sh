#!/bin/bash
# Prüft die beiden Skripte, die ZynSimple per Drop-in an zynthian.service hängt – ohne Zynthian, ohne systemd:
#   dj/zynthian-stopp.sh      beendet die Oberfläche zügig (bitten → beenden → abschießen)
#   dj/zynthian-start-vor.sh  wartet vor dem Start, bis der Ton-Server JACK bereit ist
cd "$(dirname "$0")/.." || exit 1
T=$(mktemp -d); trap 'pkill -f "$T/zynthian_main.py" 2>/dev/null; rm -rf "$T"' EXIT
FEHLER=0
soll() { if [ "$1" = 0 ]; then echo "✓ $2"; else echo "✗ $2   $3"; FEHLER=$((FEHLER + 1)); fi; }
jetzt() { date +%s.%N; }
dauer() { echo "$(jetzt) - $1" | bc; }

# Attrappe der Oberfläche: $1 = geht-auf-bitte | nur-term | haengt
cat > "$T/zynthian_main.py" <<'PY'
import signal, sys, time
art = sys.argv[1]
if art == "geht-auf-bitte":
    signal.signal(signal.SIGUSR1, lambda *a: sys.exit(101))
else:
    signal.signal(signal.SIGUSR1, signal.SIG_IGN)
if art == "haengt":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
while True:
    time.sleep(0.05)
PY
# Attrappe für send_osc: „bittet“ die Oberfläche per SIGUSR1
mkdir -p "$T/bin"
printf '#!/bin/bash\npkill -USR1 -f "%s/zynthian_main.py"\n' "$T" > "$T/bin/send_osc"; chmod +x "$T/bin/send_osc"

stoppen() {  # $1 = Art → gibt die Dauer aus
  python3 "$T/zynthian_main.py" "$1" & local P=$!
  sleep 0.4
  local t0; t0=$(jetzt)
  PATH="$T/bin:$PATH" ZS_STOPP_WARTEN=1 ZS_STOPP_LOG="$T/stopp.log" bash dj/zynthian-stopp.sh >/dev/null
  local d; d=$(dauer "$t0")
  kill -0 $P 2>/dev/null && { echo "lebt-noch"; kill -9 $P; return; }
  wait $P 2>/dev/null; echo "$d $?"
}

read -r D RC <<< "$(stoppen geht-auf-bitte)"
[ "$RC" = 101 ] && [ "$(echo "$D < 1.0" | bc)" = 1 ]; soll $? "Oberfläche geht auf Bitte: sofort fertig, sauberer Rückgabewert 101" "$D s, rc=$RC"
read -r D RC <<< "$(stoppen nur-term)"
[ "$RC" = 143 ] && [ "$(echo "$D < 2.5" | bc)" = 1 ]; soll $? "Oberfläche reagiert nicht auf die Bitte: wird nach der Wartezeit beendet" "$D s, rc=$RC"
read -r D RC <<< "$(stoppen haengt)"
[ "$RC" = 137 ] && [ "$(echo "$D < 6.0" | bc)" = 1 ]; soll $? "Oberfläche hängt ganz: wird abgeschossen – statt 40 s höchstens wenige Sekunden" "$D s, rc=$RC"
t0=$(jetzt); ZS_STOPP_LOG="$T/stopp.log" bash dj/zynthian-stopp.sh; [ "$(echo "$(dauer "$t0") < 0.5" | bc)" = 1 ]; soll $? "läuft keine Oberfläche, kehrt der Stopp sofort zurück"
# Bitte angenommen oder nicht? (22.–24.12.2026: 8× „abgeschossen nach 11,3 s“ – die Bitte kam nie an)
A="$T/angenommen"
lauf() {  # $1 = angenommen? → Dauer mit der echten Wartezeit
  python3 "$T/zynthian_main.py" haengt & local P=$!
  sleep 0.4
  printf '#!/bin/bash\n[ "%s" = ja ] && echo 1 > "%s"\nexit 0\n' "$1" "$A" > "$T/bin/send_osc"
  local t0; t0=$(jetzt)
  PATH="$T/bin:$PATH" ZS_ENDE_ANGENOMMEN="$A" ZS_STOPP_LOG="$T/stopp2.log" bash dj/zynthian-stopp.sh >/dev/null
  dauer "$t0"; wait $P 2>/dev/null
}
D=$(lauf nein); [ "$(echo "$D < 7.5" | bc)" = 1 ]; soll $? "Bitte kommt nicht an: nach gut 6 s abgeschossen statt nach 11,3 s" "$D s"
D=$(lauf ja); [ "$(echo "$D > 9.5 && $D < 12.5" | bc)" = 1 ]; soll $? "Bitte angenommen (sichert gerade): volle 8 s Zeit" "$D s"
ARTEN=$(awk '{print $4}' "$T/stopp.log" | tr '\n' ' ')
[ "$ARTEN" = "selbst term kill " ]; soll $? "Stopp-Protokoll: Art je Beenden (selbst · term · kill) mit Dauer" "$ARTEN · $(cat "$T/stopp.log")"

# --- Start: auf JACK warten ---
cat > "$T/bin/jack_lsp" <<JL
#!/bin/bash
N=\$(cat "$T/zaehler" 2>/dev/null || echo 0); N=\$((N + 1)); echo \$N > "$T/zaehler"
[ \$N -ge \${JACK_AB:-4} ]
JL
chmod +x "$T/bin/jack_lsp"
rm -f "$T/zaehler"; t0=$(jetzt); PATH="$T/bin:$PATH" JACK_AB=4 bash dj/zynthian-start-vor.sh; RC=$?; D=$(dauer "$t0")
[ "$RC" = 0 ] && [ "$(cat "$T/zaehler")" = 4 ] && [ "$(echo "$D > 0.6 && $D < 3" | bc)" = 1 ]; soll $? "Start wartet, bis JACK bereit ist (hier beim 4. Versuch)" "$D s, Versuche $(cat "$T/zaehler")"
rm -f "$T/zaehler"; t0=$(jetzt); PATH="$T/bin:$PATH" JACK_AB=999 ZS_JACK_VERSUCHE=5 bash dj/zynthian-start-vor.sh >/dev/null; RC=$?; D=$(dauer "$t0")
[ "$RC" = 0 ] && [ "$(echo "$D < 4" | bc)" = 1 ]; soll $? "kommt JACK gar nicht, hält das den Start nur begrenzt auf (und bricht ihn nicht ab)" "$D s rc=$RC"
rm -f "$T/bin/jack_lsp"; t0=$(jetzt); PATH="$T/bin:/usr/bin:/bin" bash dj/zynthian-start-vor.sh; RC=$?
if command -v jack_lsp >/dev/null 2>&1; then echo "– (jack_lsp ist hier installiert, Test „ohne Werkzeug“ übersprungen)"; else
  [ "$RC" = 0 ] && [ "$(echo "$(dauer "$t0") < 0.5" | bc)" = 1 ]; soll $? "ohne jack_lsp wird nicht gewartet"; fi

# --- Drop-in: gültige systemd-Syntax, ExecStop ersetzt das Original ---
grep -q '^ExecStop=$' dj/zynthian-zynsimple.conf && grep -q '^ExecStop=-.*zynthian-stopp.sh' dj/zynthian-zynsimple.conf \
  && grep -q '^ExecStartPre=-.*zynthian-start-vor.sh' dj/zynthian-zynsimple.conf && ! grep -q '\$' dj/zynthian-zynsimple.conf
soll $? "Drop-in: Start-Vorbereitung und eigener Stopp eingetragen, ohne \$-Variablen (systemd würde sie ersetzen)"
if command -v systemd-analyze >/dev/null 2>&1; then
  mkdir -p "$T/u/zynthian.service.d"
  printf '[Service]\nExecStart=/bin/true\nExecStop=/bin/false\n' > "$T/u/zynthian.service"
  cp dj/zynthian-zynsimple.conf "$T/u/zynthian.service.d/zynsimple.conf"
  AUS=$(SYSTEMD_UNIT_PATH="$T/u" systemd-analyze verify "$T/u/zynthian.service" 2>&1 | grep -i -E "zynsimple.conf|Unknown|Invalid|failed to parse")
  [ -z "$AUS" ]; soll $? "Drop-in: systemd nimmt die Datei an" "$AUS"
fi

[ "$FEHLER" = 0 ] && echo && echo "alles gut" || { echo; echo "$FEHLER Problem(e)"; exit 1; }

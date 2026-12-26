#!/bin/bash
# Ton-Wache (dj/ton-wache.sh): greift nur ein, wenn die Soundkarte 5 s lang gar nicht läuft – mit den Werten vom Gerät (25.12.2026)
HIER="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
F=0
pruef() { if [ "$1" = 0 ]; then echo "ok   $2"; else echo "FEHLER $2  ($(tr '\n' '|' < "$T/rufe" 2>/dev/null))"; F=$((F + 1)); fi; }
mkdir -p "$T/bin" "$T/asound/card2/pcm0p/sub0" "$T/proc/700" "$T/proc/800"
echo jackd > "$T/proc/700/comm"; echo mixxx > "$T/proc/800/comm"
cat > "$T/bin/systemctl" <<'S'
#!/bin/bash
echo "systemctl $*" >> "$T/rufe"
case "$1" in is-active) [ "${*: -1}" = "$(cat "$T/programm")" ]; exit $? ;; restart) [ -e "$T/haengt" ] && { rm -f "$T/haengt"; exit 1; } ;; esac
exit 0
S
printf '#!/bin/bash\necho "pkill $*" >> "$T/rufe"\n' > "$T/bin/pkill"
chmod +x "$T/bin/"*
export T PATH="$T/bin:$PATH" ZS_ASOUND="$T/asound" ZS_PROC="$T/proc" ZS_WACHE_LOG="$T/log" ZS_TON_PAUSE=0.02 ZS_TON_ALTER=100
S="$T/asound/card2/pcm0p/sub0/status"
stand() { printf 'state: %s\nowner_pid   : %s\ntrigger_time: 247579.641506029\ntstamp      : 247579.681025766\ndelay       : 0\navail       : 264\navail_max   : 264\n-----\nhw_ptr      : %s\nappl_ptr    : 256\n' "$1" "$2" "$3" > "$S.neu"; mv "$S.neu" "$S"; }
lauf() { : > "$T/rufe"; : > "$T/log"; bash "$HIER/dj/ton-wache.sh" einmal; }

echo imres-buehne.service > "$T/programm"
stand RUNNING 700 5760000; lauf; [ $? = 1 ] && ! grep -q restart "$T/rufe"; pruef $? "Karte läuft: nichts"
echo closed > "$S"; lauf; [ $? = 1 ] && ! grep -q restart "$T/rufe"; pruef $? "Karte frei: nichts"
stand XRUN 800 264; lauf; [ $? = 1 ] && ! grep -q restart "$T/rufe"; pruef $? "Mixxx hält die Karte (DJ-Pult): nichts"
stand XRUN 700 264; ZS_TON_ALTER=3 lauf; [ $? = 1 ] && ! grep -q restart "$T/rufe"; pruef $? "jackd gerade erst gestartet: nichts"
# einzelner Aussetzer: gleich danach läuft sie wieder
stand XRUN 700 264; (sleep 0.12; stand RUNNING 700 30000) & lauf; r=$?; wait
[ $r = 1 ] && ! grep -q restart "$T/rufe"; pruef $? "einzelner Aussetzer, der sich fängt: nichts"
# viele Aussetzer, aber dazwischen kommt Ton
stand XRUN 700 264; (for _ in 1 2 3; do sleep 0.05; stand RUNNING 700 14000; sleep 0.05; stand XRUN 700 264; done) & lauf; r=$?; wait
[ $r = 1 ] && ! grep -q restart "$T/rufe"; pruef $? "viele Aussetzer, dazwischen Ton: nichts"
stand XRUN 700 264; lauf; r=$?
[ $r = 0 ] && grep -q "restart jack2" "$T/rufe" && grep -q "pkill.*imres/profil" "$T/rufe" && grep -q "TON steht" "$T/log"; pruef $? "Barden Beats, Karte steht: Ton-Server und Browser neu"
stand RUNNING 700 256; echo tekk-maschine.service > "$T/programm"; lauf; r=$?
[ $r = 0 ] && grep -q "restart jack2" "$T/rufe" && ! grep -qE "pkill|tekk-maschine.service$" <(grep -v is-active "$T/rufe"); pruef $? "Tekk-Maschine: nur der Ton-Server (sie fängt sich selbst)"
echo zynthian.service > "$T/programm"; stand XRUN 700 128; lauf
[ "$(grep -vE 'is-active' "$T/rufe" | tr '\n' '|')" = "systemctl stop zynthian.service|systemctl restart jack2.service|systemctl start --no-block zynthian.service|" ]; pruef $? "Mischpult: sichern und beenden, Ton-Server neu, wieder an"
touch "$T/haengt"; lauf; grep -q "kill -s KILL jack2" "$T/rufe" && [ "$(grep -c 'restart jack2' "$T/rufe")" = 2 ]; pruef $? "Ton-Server hängt beim Neustart: hart beenden, nochmal"
grep -q 'ton-wache.sh' "$HIER/dj/zynsimple-wache.sh"; pruef $? "die Wache startet die Ton-Wache"
[ $F = 0 ] && echo "Ton-Wache: alles in Ordnung" || echo "Ton-Wache: $F Fehler"
[ $F = 0 ]

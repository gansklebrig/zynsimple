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
case "$1" in is-active) [ "${*: -1}" = "$(cat "$T/programm")" ]; exit $? ;; restart) [ -e "$T/haengt" ] && { rm -f "$T/haengt"; exit 1; }; n=$(cat "$T/zaeh" 2>/dev/null || echo 0)
  if [ "$n" -gt 0 ]; then echo $((n - 1)) > "$T/zaeh"; else sed -i "s/^state: .*/state: RUNNING/; s/^hw_ptr .*/hw_ptr      : 96000/" "$T/asound/card2/pcm0p/sub0/status"; fi ;; esac
exit 0
S
printf '#!/bin/bash\necho "pkill $*" >> "$T/rufe"\n' > "$T/bin/pkill"
chmod +x "$T/bin/"*
export T PATH="$T/bin:$PATH" ZS_ASOUND="$T/asound" ZS_PROC="$T/proc" ZS_WACHE_LOG="$T/log" ZS_TON_PAUSE=0.02 ZS_TON_ALTER=100 ZS_TON_WARTEN=0.01 ZS_TON_WER=0.05 ZS_SHM="$T/shm" ZS_TON_ANSCHLUSS=0.01 ZS_TON_STAPEL="$T/stapel"
mkdir -p "$T/shm"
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
touch "$T/haengt"; stand XRUN 700 128; lauf; grep -q "kill -s KILL jack2" "$T/rufe" && [ "$(grep -c 'restart jack2' "$T/rufe")" = 2 ]; pruef $? "Ton-Server hängt beim Neustart: hart beenden, nochmal"
echo 2 > "$T/zaeh"; stand XRUN 700 128; lauf
[ "$(grep -c 'restart jack2' "$T/rufe")" = 3 ] && [ "$(tail -1 "$T/rufe")" = "systemctl start --no-block zynthian.service" ] && [ "$(grep -c 'noch immer' "$T/log")" = 2 ]; pruef $? "nach dem Neustart steht sie noch: nochmal – das Mischpult erst, wenn der Ton läuft"
# wer hängt? zwei Programme bei JACK: 901 rührt sich, 902 nicht; 903 ist nicht bei JACK
faden() { mkdir -p "$T/proc/$1/task/$1"; echo "$2" > "$T/proc/$1/comm"; echo "7f00 r-xp /usr/lib/$3" > "$T/proc/$1/maps"
  printf 'Name:\t%s\nvoluntary_ctxt_switches:\t%s\n' "$2" "$4" > "$T/proc/$1/task/$1/status"
  echo "$1 (a b) S 1 1 1 0 -1 0 0 0 0 0 0 0 0 0 -2 0 1 0 5 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 70 1 0" > "$T/proc/$1/task/$1/stat"; }
faden 901 zynmixer libjack.so.0 5; faden 902 python3 libjack.so.0 5; faden 903 mixxx libasound.so 5
stand XRUN 700 128; (for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30; do sleep 0.03; faden 901 zynmixer libjack.so.0 $((5 + i)); done) & lauf; wait
grep -q "ohne Regung: python3(902)$" "$T/log"; pruef $? "schreibt auf, wer hängt: $(grep Regung "$T/log" | cut -c21-)"
# … und welcher Anschluss: zynseq bleibt geweckt, die anderen nicht (oder nur manchmal); system/freewheel zählen nicht
merker() { printf "\\x0$2\\0\\0\\0\\0\\0\\0\\0\\0\\0\\0\\0" > "$T/shm/jack_sem.0_default_$1"; }
merker zynseq 1; merker zynmixer_chan 0; merker system 1; merker freewheel 0; merker jalv-01 0
stand XRUN 700 128; lauf; grep -q "antwortet nicht: zynseq · " "$T/log"; pruef $? "nennt den Anschluss: $(grep antwortet "$T/log" | cut -c21-)"
# ein Programm, das schon vor dem Ton-Server lief, kann nicht schuld sein (30.12.2026: immer „python3(1132)“)
echo "700 (jackd) S 1 1 1 0 -1 0 0 0 0 0 0 0 0 0 -2 0 1 0 900 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 70 1 0" > "$T/proc/700/stat"
stand XRUN 700 128; lauf; grep -q "ohne Regung: keins$" "$T/log"; pruef $? "älter als der Ton-Server: unbeteiligt"
grep -q 'ton-wache.sh' "$HIER/dj/zynsimple-wache.sh"; pruef $? "die Wache startet die Ton-Wache"
[ $F = 0 ] && echo "Ton-Wache: alles in Ordnung" || echo "Ton-Wache: $F Fehler"
[ $F = 0 ]

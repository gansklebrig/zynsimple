#!/bin/bash
# DJ-Pult-Start (zynsimple-dj dj) mit nachgebautem systemctl: hängt das Mischpult beim Beenden, wird es nach 25 s hart
# beendet, und der Start gelingt trotzdem (Dauertest 6.12.: 7× „DJ-Pult nach 180 s nicht gestartet“ nach dem Mischpult).
# Scheitert der Start, versucht er es dreimal und schreibt jeden Versuch ins Start-Protokoll.
set -u
HIER="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d)
mkdir -p "$T/bin" "$T/zustand"
cat > "$T/bin/systemctl" <<'EOS'
#!/bin/bash
Z="$ZUSTAND"; echo "$*" >> "$Z/aufrufe"
case "$1" in
  is-active) [ "$2" = "-q" ] && { [ "$(cat "$Z/$3" 2>/dev/null)" = active ]; exit; }; cat "$Z/$2" 2>/dev/null || echo inactive ;;
  stop) [ -f "$Z/$2.haengt" ] && { echo deactivating > "$Z/$2"; sleep 30; exit 1; }; echo inactive > "$Z/$2" ;;
  kill) rm -f "$Z/${@: -1}.haengt"; echo inactive > "$Z/${@: -1}" ;;
  start) D="${@: -1}"; N=$(cat "$Z/versuche" 2>/dev/null || echo 0); echo $((N + 1)) > "$Z/versuche"
         if [ "$((N + 1))" -le "${SCHEITERN:-0}" ]; then echo "Job for $D canceled." >&2; exit 1; fi
         grep -q "^active" "$Z/zynthian.service" 2>/dev/null && { echo "zynthian läuft noch" >&2; exit 1; }
         echo active > "$Z/$D" ;;
  reset-failed) ;;
esac
exit 0
EOS
printf '#!/bin/sh\nexit 0\n' > "$T/bin/mixxx"; cp "$T/bin/mixxx" "$T/bin/modprobe"; cp "$T/bin/mixxx" "$T/bin/logger"
printf '#!/bin/sh\n[ "$1" = 2 ] && exit 0; exec /bin/sleep "$@"\n' > "$T/bin/sleep"
chmod +x "$T/bin/"*
export PATH="$T/bin:$PATH" ZUSTAND="$T/zustand" ZS_WECHSEL_MERKER="$T/merker" ZS_DJ_LOSGELOEST=1 \
       ZS_DJ_START_LOG="$T/start.log" ZS_DJ_SPERRE="$T/start.lock"
F=0
pruef() { if [ "$1" = 0 ]; then echo "ok   $2"; else echo "FEHLER $2"; F=$((F + 1)); fi; }

# 1) Mischpult hängt beim Beenden → hart beenden → DJ-Pult läuft
echo active > "$T/zustand/zynthian.service"; touch "$T/zustand/zynthian.service.haengt"
t0=$(date +%s)
bash "$HIER/dj/zynsimple-dj" dj >/dev/null 2>&1; rc=$?
dt=$(( $(date +%s) - t0 ))
[ $rc = 0 ] && [ "$(cat "$T/zustand/zynsimple-dj.service")" = active ]; pruef $? "Mischpult hängt beim Beenden: hart beendet, DJ-Pult läuft"
grep -q "kill -s KILL zynthian.service" "$T/zustand/aufrufe"; pruef $? "Mischpult mit KILL beendet"
[ $dt -lt 40 ]; pruef $? "nicht ewig gewartet ($dt s)"
grep -q "hängt beim Beenden" "$ZS_DJ_START_LOG"; pruef $? "im Start-Protokoll vermerkt"
grep -q -- "--job-mode=replace-irreversibly" "$T/zustand/aufrufe"; pruef $? "Start kann nicht still abgebrochen werden"

# 1b) Der Ton-Server beendet sich nicht (23.12.2026: Dienst-Start wartete still 90 s auf ihn) → nach 5 s hart beenden
rm -f "$T/zustand/"*; echo active > "$T/zustand/jack2.service"; touch "$T/zustand/jack2.service.haengt"
t0=$(date +%s)
bash "$HIER/dj/zynsimple-dj" dj >/dev/null 2>&1; rc=$?
dt=$(( $(date +%s) - t0 ))
[ $rc = 0 ] && [ $dt -lt 12 ] && grep -q "kill -s KILL jack2.service" "$T/zustand/aufrufe"; pruef $? "Ton-Server hängt: hart beendet, DJ-Pult läuft nach $dt s"

# 2) Start scheitert zweimal (Auftrag abgebrochen) → dritter Versuch klappt
rm -f "$T/zustand/"*; echo active > "$T/zustand/zynthian.service"
SCHEITERN=2 bash "$HIER/dj/zynsimple-dj" dj >/dev/null 2>&1; rc=$?
[ $rc = 0 ] && [ "$(cat "$T/zustand/versuche")" = 3 ]; pruef $? "zweimal gescheitert, im dritten Versuch gestartet"
grep -q "Versuch 2: Start gescheitert" "$ZS_DJ_START_LOG"; pruef $? "Fehlversuche im Protokoll"

# 3) scheitert immer → Fehler, kein Hängen
rm -f "$T/zustand/"*
SCHEITERN=9 bash "$HIER/dj/zynsimple-dj" dj >/dev/null 2>&1; rc=$?
[ $rc != 0 ] && grep -q "auch im 3. Versuch nicht" "$ZS_DJ_START_LOG"; pruef $? "nach drei Versuchen: Fehler gemeldet"

rm -rf "$T"
[ $F = 0 ] && echo "DJ-Start-Test: alles in Ordnung" || { echo "$F Fehler"; exit 1; }

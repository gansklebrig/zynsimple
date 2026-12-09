#!/bin/bash
# DJ-Start schneller (11.36) – mit Attrappen, ohne Zynthian:
#  1) zynsimple-dj dj: Zeitmarken anfang → platz → dienst in dieser Reihenfolge; die Bibliotheks-Prüfung läuft parallel
#     zum Beenden des Mischpults und ist fertig, BEVOR der Dienst startet (nie zwei Prüfungen zugleich)
#  2) zwei Starts zugleich → der Dienst wird genau einmal gestartet (nie zwei Mixxx)
#  3) Start scheitert dreimal → Fehler, keine „dienst“-Marke; nach dem Ende ohne Ziel geht es zurück ins Mischpult
#  4) dj-sitzung.sh: Helfer → Einrichten → Mixxx, keine festen Wartezeiten mehr vor dem Mixxx-Start, Zeitmarken
#     sitzung → einrichten-anfang → einrichten-ende → mixxx, Stick-Info im Hintergrund
#  5) Dauertest-Bericht liest die Marken: „DJ-Start: x s (davon …)“
set -u
HIER="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
mkdir -p "$T/bin" "$T/zustand" "$T/zs/dj" "$T/daten/.mixxx"
F=0
pruef() { if [ "$1" = 0 ]; then echo "ok   $2"; else echo "FEHLER $2"; F=$((F + 1)); fi; }
jetzt() { date +%s.%N; }

# --- Attrappen -------------------------------------------------------------------------------------------------------
cat > "$T/bin/systemctl" <<'EOS'
#!/bin/bash
Z="$ZUSTAND"; echo "$(date +%s.%N) systemctl $*" >> "$Z/aufrufe"
case "$1" in
  is-active) [ "$2" = "-q" ] && { [ "$(cat "$Z/$3" 2>/dev/null)" = active ]; exit; }; cat "$Z/$2" 2>/dev/null || echo inactive ;;
  stop) /bin/sleep "${STOPP_DAUER:-0}"; echo inactive > "$Z/$2" ;;
  start) D="${@: -1}"
         [ "$2" = "--no-block" ] && { echo active > "$Z/$D"; exit 0; }
         N=$(cat "$Z/versuche" 2>/dev/null || echo 0); echo $((N + 1)) > "$Z/versuche"
         if [ "$((N + 1))" -le "${SCHEITERN:-0}" ]; then echo "Job for $D canceled." >&2; exit 1; fi
         /bin/sleep 0.3; echo active > "$Z/$D" ;;
  list-jobs|reset-failed|kill) ;;
esac
exit 0
EOS
printf '#!/bin/sh\nexit 0\n' > "$T/bin/modprobe"; cp "$T/bin/modprobe" "$T/bin/logger"
printf '#!/bin/sh\nexit 0\n' > "$T/bin/mixxx"
# sleep: jede Wartezeit mitschreiben (Zeit, Dauer), dann wirklich warten
cat > "$T/bin/sleep" <<'EOS'
#!/bin/sh
echo "$(date +%s.%N) sleep $*" >> "$ZUSTAND/schlaf"
exec /bin/sleep "$@"
EOS
# Selbstheilung (Bibliotheks-Prüfung vor Mixxx): dauert 1,5 s
cat > "$T/zs/dj/selbstheilung.py" <<'EOS'
import os, sys, time
z = os.environ["ZUSTAND"]
open(os.path.join(z, "aufrufe"), "a").write(f"{time.time():.3f} selbstheilung-anfang {' '.join(sys.argv[1:])}\n")
time.sleep(1.5)
open(os.path.join(z, "aufrufe"), "a").write(f"{time.time():.3f} selbstheilung-ende\n")
EOS
chmod +x "$T/bin/"*
export PATH="$T/bin:$PATH" ZUSTAND="$T/zustand" ZS_WECHSEL_MERKER="$T/merker" ZS_DJ_LOSGELOEST=1 ZS_LOSGELOEST=1 \
       ZS_DJ_START_LOG="$T/start.log" ZS_DJ_SPERRE="$T/start.lock" ZS_DIR="$T/zs" ZS_DJ_DATEN="$T/daten"

# --- 1) Reihenfolge, Zeitmarken, Vorarbeit parallel -----------------------------------------------------------------
echo active > "$T/zustand/zynthian.service"
t0=$(jetzt)
STOPP_DAUER=1.5 bash "$HIER/dj/zynsimple-dj" dj >/dev/null 2>&1; rc=$?
dt=$(echo "$(jetzt) - $t0" | bc)
[ $rc = 0 ] && [ "$(cat "$T/zustand/zynsimple-dj.service")" = active ]; pruef $? "DJ-Pult gestartet"
M=$(grep -o "MARKE [a-z-]*" "$ZS_DJ_START_LOG" | awk '{print $2}' | tr '\n' ' ')
[ "$M" = "anfang platz dienst " ]; pruef $? "Zeitmarken in der richtigen Reihenfolge ($M)"
grep -q "ZEIT vorab-bibliothek [0-9]" "$ZS_DJ_START_LOG"; pruef $? "Dauer der Bibliotheks-Prüfung steht im Protokoll"
grep -q "ZEIT vorab-warten [0-9]" "$ZS_DJ_START_LOG"; pruef $? "Wartezeit auf die Prüfung steht im Protokoll"
grep -q "selbstheilung-anfang --vor-mixxx" "$T/zustand/aufrufe"; pruef $? "Bibliothek wird vorab geprüft (--vor-mixxx)"
ende_pruefung=$(awk '/selbstheilung-ende/{print $1}' "$T/zustand/aufrufe")
dienst_start=$(awk '/systemctl start --job-mode/{print $1}' "$T/zustand/aufrufe")
[ -n "$ende_pruefung" ] && [ -n "$dienst_start" ] && [ "$(echo "$ende_pruefung <= $dienst_start" | bc)" = 1 ]
pruef $? "Prüfung ist fertig, bevor der Dienst startet"
# Mischpult beenden (1,5 s) und Prüfung (1,5 s) liefen gleichzeitig: zusammen deutlich unter 3 s
[ "$(echo "$dt < 2.8" | bc)" = 1 ]; pruef $? "Vorarbeit parallel zum Beenden des Mischpults (gesamt $dt s)"
grep -q "Versuch [0-9]" "$ZS_DJ_START_LOG" && grep -q "DJ-Pult gestartet (Versuch 1)" "$ZS_DJ_START_LOG"
pruef $? "„Wer startete“-Protokoll wie bisher"

# --- 2) zwei Starts zugleich → nur einer ---------------------------------------------------------------------------
rm -f "$T/zustand/"* "$ZS_DJ_START_LOG"; echo active > "$T/zustand/zynthian.service"
bash "$HIER/dj/zynsimple-dj" dj >/dev/null 2>&1 &
bash "$HIER/dj/zynsimple-dj" dj >/dev/null 2>&1 &
wait
[ "$(cat "$T/zustand/versuche")" = 1 ]; pruef $? "zwei Starts zugleich: Dienst genau einmal gestartet (nie zwei Mixxx)"

# --- 3) scheitert dreimal → Fehler; Rückfall ins Mischpult ----------------------------------------------------------
rm -f "$T/zustand/"* "$ZS_DJ_START_LOG"; echo active > "$T/zustand/zynthian.service"
SCHEITERN=9 bash "$HIER/dj/zynsimple-dj" dj >/dev/null 2>&1; rc=$?
[ $rc != 0 ] && grep -q "auch im 3. Versuch nicht" "$ZS_DJ_START_LOG" && ! grep -q "MARKE dienst" "$ZS_DJ_START_LOG"
pruef $? "dreimal gescheitert: Fehler gemeldet, keine Dienst-Marke"
[ "$(grep -c "MARKE platz" "$ZS_DJ_START_LOG")" = 3 ]; pruef $? "drei Versuche, jeder mit Marke"
grep "sleep" "$T/zustand/schlaf" 2>/dev/null | grep -q " sleep 2$"; pruef $? "zwischen Fehlversuchen weiter kurz Pause (Stabilität unverändert)"
rm -f "$T/zustand/"*
# nach-ende: nichts läuft, kein Ziel → zurück ins Mischpult (Ziel-Datei liegt in /run – dort nur nachsehen)
ZS_LOSGELOEST=1 timeout 20 bash "$HIER/dj/zynsimple-dj" nach-ende >/dev/null 2>&1
grep -q "systemctl start --no-block zynthian.service" "$T/zustand/aufrufe"; pruef $? "Rückfall: nach dem Ende startet das Mischpult"

# --- 4) dj-sitzung.sh mit Attrappen ---------------------------------------------------------------------------------
rm -f "$T/zustand/"* "$ZS_DJ_START_LOG"
S="$T/sitzung"; mkdir -p "$S" "$T/home/.mixxx/controllers"
cp "$HIER/dj/dj-sitzung.sh" "$HIER/dj/mixxx-fehlersuche.sh" "$S/"
for n in dj-helfer dj-web dj-knopf dj-hud; do
  printf 'import os, sys, time\nopen(os.environ["ZUSTAND"] + "/ablauf", "a").write(f"{time.time():.3f} %s\\n")\ntime.sleep(20)\n' "$n" > "$S/$n.py"
done
printf 'import os, sys, time\nopen(os.environ["ZUSTAND"] + "/ablauf", "a").write(f"{time.time():.3f} dj-splash\\n")\n' > "$S/dj-splash.py"
printf 'import os, sys, time\nopen(os.environ["ZUSTAND"] + "/ablauf", "a").write(f"{time.time():.3f} absturz_titel\\n")\n' > "$S/absturz_titel.py"
cat > "$S/dj-einrichten.py" <<'EOS'
import os, sys, time
open(os.environ["ZUSTAND"] + "/ablauf", "a").write(f"{time.time():.3f} einrichten {' '.join(sys.argv[1:])}\n")
if "--nur-sticks" not in sys.argv:
    time.sleep(0.3)
EOS
for n in xset xsetroot xrandr xinput unclutter amidi; do printf '#!/bin/sh\nexit 0\n' > "$T/bin/$n"; done
cat > "$T/bin/mixxx" <<'EOS'
#!/bin/sh
echo "$(date +%s.%N) mixxx $*" >> "$ZUSTAND/ablauf"
touch "$ZS_DJ_ZIEL"
exit 0
EOS
chmod +x "$T/bin/"*
echo " 4 [VirMIDI        ]: VirMIDI - Virtual MIDI Card 1" > "$T/karten"
HOME="$T/home" ZS_DJ_ZIEL="$T/dj.ziel" ZS_ASOUND_KARTEN="$T/karten" ZS_GDB=gibt-es-nicht ZS_AUFTRITT="$T/kein-auftritt" \
  timeout 30 bash "$S/dj-sitzung.sh" >/dev/null 2>&1
sleep 0.3   # Stick-Info im Hintergrund schreibt ihre Zeile
A=$(awk '{print $2}' "$T/zustand/ablauf" | tr '\n' ' ')
pos() { echo "$A" | tr ' ' '\n' | grep -n -m1 "^$1\$" | cut -d: -f1; }
[ -n "$(pos dj-helfer)" ] && [ -n "$(pos einrichten)" ] && [ -n "$(pos mixxx)" ] \
  && [ "$(pos dj-helfer)" -lt "$(pos einrichten)" ] && [ "$(pos einrichten)" -lt "$(pos mixxx)" ]
pruef $? "Reihenfolge Helfer → Einrichten → Mixxx ($A)"
grep -q "einrichten --nur-sticks" "$T/zustand/ablauf"; pruef $? "Stick-Info läuft im Hintergrund (--nur-sticks)"
M=$(grep -o "MARKE [a-z-]*" "$ZS_DJ_START_LOG" | awk '{print $2}' | tr '\n' ' ')
[ "$M" = "sitzung einrichten-anfang einrichten-ende mixxx " ]; pruef $? "Zeitmarken der Sitzung ($M)"
t_mixxx=$(awk '/ mixxx /{print $1; exit}' "$T/zustand/ablauf")
lang=$(awk -v m="$t_mixxx" '$1 < m && $3 + 0 >= 0.5 {print $3}' "$T/zustand/schlaf" 2>/dev/null | head -n1)
[ -z "$lang" ]; pruef $? "keine feste Wartezeit (≥ 0,5 s) mehr vor dem Mixxx-Start${lang:+ (gefunden: sleep $lang)}"
! grep -q "^sleep 1" "$HIER/dj/dj-sitzung.sh"; pruef $? "„sleep 1“ vor dem Einrichten ist weg"
# ohne VirMIDI: höchstens 2 s warten, dann trotzdem weiter
rm -f "$T/zustand/"* "$ZS_DJ_START_LOG" "$T/dj.ziel"; : > "$T/karten"
t0=$(jetzt)
HOME="$T/home" ZS_DJ_ZIEL="$T/dj.ziel" ZS_ASOUND_KARTEN="$T/karten" ZS_GDB=gibt-es-nicht ZS_AUFTRITT="$T/kein-auftritt" \
  timeout 30 bash "$S/dj-sitzung.sh" >/dev/null 2>&1
dt=$(echo "$(jetzt) - $t0" | bc)
grep -q " mixxx " "$T/zustand/ablauf" && [ "$(echo "$dt < 5" | bc)" = 1 ]; pruef $? "ohne virtuellen MIDI-Anschluss: kurz gewartet, Mixxx startet trotzdem ($dt s)"
pkill -f "$S/dj-" 2>/dev/null

# --- 5) Dauertest-Bericht liest die Marken --------------------------------------------------------------------------
python3 - "$HIER" <<'EOS' || F=$((F + 1))
import importlib.util, os, sys, tempfile, time
hier = sys.argv[1]
sys.path.insert(0, os.path.join(hier, "dj"))
spec = importlib.util.spec_from_file_location("dauertest", os.path.join(hier, "dj", "dauertest.py"))
dt = importlib.util.module_from_spec(spec); spec.loader.exec_module(dt)
spec = importlib.util.spec_from_file_location("einr", os.path.join(hier, "dj", "dj-einrichten.py"))
ein = importlib.util.module_from_spec(spec); spec.loader.exec_module(ein)
spec = importlib.util.spec_from_file_location("helfer", os.path.join(hier, "dj", "dj-helfer.py"))
try:
    hel = importlib.util.module_from_spec(spec); spec.loader.exec_module(hel)
except Exception:
    hel = None
fehler = 0
def pruef(ok, text):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1
t = 1765000000.0
log = tempfile.mktemp()
def zeile(dt_, rest):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t + dt_)) + " " + rest + "\n"
with open(log, "w") as f:
    f.write(zeile(-100, f"MARKE anfang {t - 100:.3f}"))             # alter Start, außerhalb des Fensters
    f.write(zeile(0, "DJ-Pult starten"))
    f.write(zeile(0, f"MARKE anfang {t:.3f}"))
    f.write(zeile(6, f"MARKE platz {t + 6.1:.3f} 1"))
    f.write(zeile(6, "ZEIT vorab-bibliothek 1.20"))
    f.write(zeile(6, "ZEIT vorab-warten 0.00"))
    f.write(zeile(7, f"MARKE dienst {t + 6.9:.3f}"))
    f.write(zeile(7, f"MARKE sitzung {t + 7.5:.3f}"))
    f.write(zeile(8, f"MARKE einrichten-anfang {t + 7.8:.3f}"))
with open(log, "a") as f:
    pass
ein._TEILE[:] = [("bibliothek-pruefen", 0.08), ("ton", 0.12), ("analyse-pc", 0.9), ("spalten", 0.01)]
ein.teile_schreiben(log)
with open(log, "a") as f:
    f.write(zeile(10, f"MARKE einrichten-ende {t + 9.9:.3f}"))
    f.write(zeile(10, f"MARKE mixxx {t + 10.1:.3f} gdb"))
if hel is not None:
    hel.fenster_marke(log, jetzt=t + 13.4)
else:
    with open(log, "a") as f:
        f.write(zeile(13, f"MARKE mixxx-fenster {t + 13.4:.3f}"))
stopp = tempfile.mktemp()
with open(stopp, "w") as f:                                          # Mischpult ging erst nach TERM (dj/zynthian-stopp.sh)
    f.write(f"2026-12-08 11:00:00 STOPP selbst 2.10 {t - 90:.3f}\n")   # gehört zum alten Start
    f.write(f"2026-12-08 11:00:00 STOPP term 8.40 {t + 5.9:.3f}\n")
dt.STOPP_LOG = stopp
z = dt.dj_start_zeiten(t - 5, t + 60, log)
pruef(z is not None and z.get("stopp") == ("term", 8.4), f"Art des Mischpult-Endes gefunden ({z and z.get('stopp')})")
pruef(z is not None and abs(z["gesamt"] - 13.4) < 0.01, f"Gesamtzeit bis zum Mixxx-Fenster ({z and round(z['gesamt'], 2)} s)")
namen = [p[0] for p in (z or {}).get("posten", [])]
pruef(namen == ["vorige App beenden", "Dienst/JACK", "X-Start", "Bild/Helfer", "Einrichten", "bis Mixxx-Aufruf", "Mixxx bis Fenster"],
      f"alle Posten in Reihenfolge ({namen})")
text = dt.dj_start_text(z)
print("     " + text)
pruef(text.startswith("DJ-Start: 13,4 s (davon vorige App beenden 6,1 s"), "Bericht-Zeile „DJ-Start: x s (davon …)“")
pruef("vorige App beenden 6,1 s [Mischpult ging erst nach TERM (8,4 s)]" in text, "wie das Mischpult endete, steht dabei")
pruef("Einrichten 2,1 s [Analyse vom PC 0,9 · Ton 0,1 · Bibliothek prüfen 0,1]" in text, "Einrichten mit den längsten Schritten")
pruef("unter gdb" in text, "Mixxx unter gdb (Dauertest) wird genannt")
pruef("Spalten" not in text, "winzige Schritte (< 0,05 s) bleiben weg")
pruef(dt.dj_start_zeiten(t + 100, t + 200, log) is None, "kein Start im Zeitfenster → nichts")
# Bericht: Verlauf-Zeile und Schnitt je Programm
e = {"name": "DJ-Pult", "ziel": "dj", "beginn": t, "wechsel": 8.0, "dj_start": z}
b = dt.bericht([e], t, t + 300, "fertig")
pruef("            DJ-Start: 13,4 s (davon" in b if isinstance(b, str) else any("DJ-Start: 13,4 s (davon" in x for x in b),
      "im Dauertest-Bericht unter dem Verlauf")
# Notbremse: die Oberfläche schrieb vorher selbst „NOTBREMSE … <wo>“ – „ging selbst nach 7,3 s“ war in Wahrheit die Notbremse
with open(stopp, "w") as f:
    f.write(f"2026-12-09 19:17:55 NOTBREMSE 6.50 {t + 5.5:.3f} zynthian_gui.py:2810 stop\n")
    f.write(f"2026-12-09 19:17:55 STOPP selbst 6.90 {t + 5.9:.3f}\n")
nb = dt.mischpult_stopp(t - 5, t + 60, stopp)
pruef(nb == ("notbremse", 6.9, "zynthian_gui.py:2810 stop"), f"Notbremse erkannt, mit Stelle ({nb})")
z2 = dict(z, stopp=nb)
t2 = dt.dj_start_text(z2)
pruef("Mischpult-Beenden hing, Notbremse nach 6,9 s – hing in zynthian_gui.py:2810 stop" in t2, "Notbremse steht im Bericht: " + t2[:160])
pruef(dt.mischpult_stopp(t + 100, t + 200, stopp) is None, "Notbremse außerhalb des Fensters zählt nicht")
os.remove(log)
os.remove(stopp)
sys.exit(1 if fehler else 0)
EOS

[ $F = 0 ] && echo "DJ-Startzeit-Test: alles in Ordnung" || { echo "$F Fehler"; exit 1; }

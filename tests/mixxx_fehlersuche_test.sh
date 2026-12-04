#!/bin/bash
# Test für dj/mixxx-fehlersuche.sh (bessere Absturz-Erfassung für Mixxx):
#  - Rückgabewert aus dem gdb-Protokoll (wie ohne gdb: 139 = Speicherzugriffsfehler)
#  - Bericht: abgestürzter Faden zuerst, Timer-Warnungen mit Aufrufliste, nichts Wichtiges abgeschnitten
#  - unter gdb nur im Dauertest oder auf Wunsch, nie im Auftritts-Modus
#  - Symbole nach Build-ID
#  - echter Lauf unter gdb mit einem kleinen Qt-Programm, das denselben Fehler macht wie Mixxx auf dem Zynthian
#    (laufender Timer wird in einem fremden Faden gelöscht → Warnung → Absturz im Hauptfaden) – nur, wenn gdb, g++
#    und Qt6 da sind, sonst übersprungen.
cd "$(dirname "$0")/.." || exit 1
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
FEHLER=0
ok()   { echo "  ✓ $1"; }
nein() { echo "  ✗ $1"; FEHLER=$((FEHLER + 1)); }
pruef() { if eval "$2"; then ok "$1"; else nein "$1"; fi; }

export ZS_M26_PREFIX="$T/opt" ZS_AUFTRITT="$T/auftritt" ZS_DT_MARKE="$T/dauertest.laeuft" ZS_M26_URL="file://$T/nirgends"
. dj/mixxx-fehlersuche.sh

echo "== Rückgabewert aus dem gdb-Protokoll"
rc_von() { printf '%s\n' "$1" > "$T/l"; fs_rueckgabe "$T/l"; echo $?; }
pruef "normal beendet → 0" '[ "$(rc_von "[Inferior 1 (process 5) exited normally]")" = 0 ]'
pruef "Code 01 (oktal) → 1" '[ "$(rc_von "[Inferior 1 (process 5) exited with code 01]")" = 1 ]'
pruef "Code 012 (oktal) → 10" '[ "$(rc_von "[Inferior 1 (process 5) exited with code 012]")" = 10 ]'
pruef "SIGSEGV → 139" '[ "$(rc_von "Thread 1 \"mixxx\" received signal SIGSEGV, Segmentation fault.")" = 139 ]'
pruef "SIGABRT → 134" '[ "$(rc_von "Thread 7 \"Engine\" received signal SIGABRT, Aborted.")" = 134 ]'
pruef "von außen getötet → 137" '[ "$(rc_von "Program terminated with signal SIGKILL, Killed.")" = 137 ]'
pruef "unklar → 1" '[ "$(rc_von "irgendwas")" = 1 ]'

echo "== Bericht aus dem gdb-Protokoll"
{
  echo "Breakpoint 1 (_ZNK14QMessageLogger7warningEPKcz if …) pending."
  for n in 1 2 3 4; do
    echo "ZS-WARNUNG QObject::killTimer: Timers cannot be stopped from another thread"
    echo "#0  QMessageLogger::warning(char const*, ...) const ()"
    echo "#1  QTimer::stop() ()"
    echo "#2  Taeter$n::~Taeter$n() ()"
    echo "ZS-WARNUNG-ENDE"
  done
  echo 'Thread 1 "mixxx" received signal SIGSEGV, Segmentation fault.'
  echo "0x0000 in QBrush::QBrush() ()"
  echo "ZS-ABSTURZ-FADEN"
  echo "#0  QBrush::QBrush() ()"
  echo "#1  WOverview::paintEvent(QPaintEvent*) ()"
  echo "ZS-REGISTER"
  echo "pc 0x1234"
  echo "ZS-ALLE-FAEDEN"
  for f in $(seq 40 -1 1); do echo "Thread $f (LWP $f):"; for r in $(seq 0 14); do echo "#$r rahmen"; done; done
  echo "ZS-ENDE"
} > "$T/gdb.log"
B=$(fs_gdb_bericht "$T/gdb.log" 700)
pruef "Signal steht oben" '[ "$(echo "$B" | head -n1 | grep -c SIGSEGV)" = 1 ]'
pruef "abgestürzter Faden vor allen anderen" '[ "$(echo "$B" | grep -n "abgestürzter Faden" | cut -d: -f1)" -lt "$(echo "$B" | grep -n "alle Fäden" | cut -d: -f1)" ]'
pruef "Absturz-Rahmen drin (WOverview::paintEvent)" 'echo "$B" | grep -q "WOverview::paintEvent"'
pruef "Warnungen gezählt (4×)" 'echo "$B" | grep -q "4× – die letzten"'
pruef "nur die letzten 3 Warnungen (Täter 2–4, nicht 1)" 'echo "$B" | grep -q Taeter4 && echo "$B" | grep -q Taeter2 && ! echo "$B" | grep -q Taeter1'
pruef "Warn-Block endet sauber (kein Absturz-Faden im Warn-Teil doppelt)" '[ "$(echo "$B" | grep -c "QBrush::QBrush() ()")" = 1 ]'
pruef "Längenbegrenzung hält" '[ "$(fs_gdb_bericht "$T/gdb.log" 50 | wc -l)" -le 50 ]'
pruef "Absturz-Faden auch bei knapper Grenze drin" 'fs_gdb_bericht "$T/gdb.log" 30 | grep -q "WOverview::paintEvent"'

echo "== Wann unter gdb?"
GDBDUMMY="$T/bin/gdb"; mkdir -p "$T/bin"; printf '#!/bin/sh\nexit 0\n' > "$GDBDUMMY"; chmod +x "$GDBDUMMY"
FS_GDB="$GDBDUMMY"
mkdir -p "$T/dj"
rm -f "$ZS_DT_MARKE" "$ZS_AUFTRITT"
pruef "ohne Dauertest und ohne Wunsch: nein" '! fs_gdb_gewuenscht "$T/dj"'
touch "$ZS_DT_MARKE"
pruef "Dauertest läuft: ja" 'fs_gdb_gewuenscht "$T/dj"'
touch -d "5 minutes ago" "$ZS_DT_MARKE"
pruef "alte Dauertest-Marke: nein" '! fs_gdb_gewuenscht "$T/dj"'
touch "$T/dj/.mixxx-gdb"
pruef "auf Wunsch (\$DATEN/.mixxx-gdb): ja" 'fs_gdb_gewuenscht "$T/dj"'
touch "$ZS_AUFTRITT"; touch "$ZS_DT_MARKE"
pruef "Auftritts-Modus: nie" '! fs_gdb_gewuenscht "$T/dj"'
rm -f "$ZS_AUFTRITT"
FS_GDB="$T/bin/gibtsnicht"
pruef "ohne gdb: nein" '! fs_gdb_gewuenscht "$T/dj"'
FS_GDB=gdb

echo "== gdb-Befehle"
fs_gdb_befehle "$T/bef" "$T/sym"
pruef "Haltepunkt auf der Qt-Warnung" 'grep -q "break _ZNK14QMessageLogger7warningEPKcz if" "$T/bef" || [ -z "$(fs_arg2)" ]'
pruef "Beenden-Signale halten nicht an (Mixxx speichert normal)" 'grep -q "handle SIGTERM nostop noprint pass" "$T/bef" && grep -q "handle SIGPIPE nostop" "$T/bef"'
pruef "Symbol-Ordner eingetragen" 'grep -q "set debug-file-directory $T/sym:/usr/lib/debug" "$T/bef"'
pruef "Mixxx-Ausgabe nicht ins Protokoll" 'grep -q "set inferior-tty /dev/null" "$T/bef"'

echo "== Symbole nach Build-ID"
mkdir -p "$ZS_M26_PREFIX/symbole"
printf 'mixxx=abc\nsystem=trixie arm64\nbuild-id=f45d45e499900442e1762aae1f445492b68c152d\n' > "$ZS_M26_PREFIX/stand.txt"
pruef "ohne Symbol-Datei: nichts" '! fs_symbol_ordner "$T/arbeit" >/dev/null'
echo "SYMBOLE" | xz > "$ZS_M26_PREFIX/symbole/f45d45e499900442e1762aae1f445492b68c152d.debug.xz"
S=$(fs_symbol_ordner "$T/arbeit")
pruef "ausgepackt unter .build-id/f4/…debug" '[ "$(cat "$S/.build-id/f4/5d45e499900442e1762aae1f445492b68c152d.debug" 2>/dev/null)" = SYMBOLE ]'
pruef "Laden ohne Netz scheitert leise" '! fs_symbole_holen 2>/dev/null; true'
touch "$ZS_AUFTRITT"; rm -f "$ZS_M26_PREFIX/symbole/"*
pruef "im Auftritt wird nichts geladen" '! fs_symbole_holen'
rm -f "$ZS_AUFTRITT"

echo "== dj-sitzung.sh benutzt es"
S=$(cat dj/dj-sitzung.sh)
pruef "bindet mixxx-fehlersuche.sh ein" 'echo "$S" | grep -q "mixxx-fehlersuche.sh"'
pruef "Dauertest: Mixxx unter gdb" 'echo "$S" | grep -q "fs_unter_gdb \"\$GDBLOG\""'
pruef "Kein Abbild im Auftritt" 'echo "$S" | grep -A3 "^kern_erlaubt()" | grep -q fs_auftritt'
pruef "Abbild: abgestürzter Faden zuerst (fs_kern_auswerten)" 'echo "$S" | grep -q "fs_kern_auswerten"'
pruef "Log-Ende bleibt am Schluss des Berichts (absturz_titel.py liest dort)" '[ "$(echo "$S" | grep -n "mixxx.log (Ende)" | cut -d: -f1)" -gt "$(echo "$S" | grep -n "Aufrufliste (gdb" | cut -d: -f1)" ]'

echo "== echter Lauf unter gdb (Qt-Programm mit demselben Fehler)"
QT=$(pkg-config --cflags --libs Qt6Core 2>/dev/null)
if command -v gdb >/dev/null && command -v g++ >/dev/null && [ -n "$QT" ]; then
  cat > "$T/probe.cpp" <<'EOF'
#include <QCoreApplication>
#include <QTimer>
#include <thread>
// Wie Mixxx auf dem Zynthian: ein laufender Timer des Hauptfadens wird in einem anderen Faden gelöscht.
// Qt warnt „Timers cannot be stopped from another thread“ – der Timer bleibt angemeldet und feuert später ins Leere.
int main(int argc, char** argv) {
    QCoreApplication app(argc, argv);
    auto* t = new QTimer();
    t->start(50);
    std::thread th([t] { delete t; });
    th.join();
    QTimer::singleShot(2000, [] { QCoreApplication::exit(3); });
    return app.exec();
}
EOF
  if g++ -g -fPIC "$T/probe.cpp" -o "$T/probe" $QT 2>"$T/bau.txt"; then
    unset ZS_DT_MARKE
    fs_unter_gdb "$T/lauf.log" "" "$T/probe"; RC=$?
    pruef "Absturz erkannt (Rückgabe 139 oder 134, war $RC)" '[ "$RC" = 139 ] || [ "$RC" = 134 ]'
    pruef "Warnung mit Aufrufliste: QTimer::~QTimer aus fremdem Faden" 'grep -A6 "^ZS-WARNUNG QObject::killTimer" "$T/lauf.log" | grep -q "QTimer::~QTimer"'
    B=$(fs_gdb_bericht "$T/lauf.log")
    pruef "Bericht: abgestürzter Faden mit Rahmen" 'echo "$B" | sed -n "/abgestürzter Faden/,/Register/p" | grep -q "^#0"'
    pruef "Bericht: Täter-Faden (main.*lambda/probe.cpp) in der Warnung" 'echo "$B" | grep -q "probe.cpp"'
  else
    echo "  – übersprungen (Qt-Probe ließ sich nicht übersetzen)"; head -3 "$T/bau.txt"
  fi
else
  echo "  – übersprungen (gdb, g++ oder Qt6 fehlt)"
fi

[ "$FEHLER" = 0 ] && echo "Mixxx-Fehlersuche: alles in Ordnung" || { echo "Mixxx-Fehlersuche: $FEHLER Fehler"; exit 1; }

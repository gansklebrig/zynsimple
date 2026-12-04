#!/bin/bash
# Fehlersuche für Mixxx – wird von dj-sitzung.sh eingebunden („source“), lässt sich aber auch einzeln testen
# (tests/mixxx_fehlersuche_test.sh).
#
# Warum: Die Absturz-Berichte bis 8.3 halfen kaum weiter.
#   - gdb schrieb erst 370 Zeilen Bibliotheken, dann alle Fäden von 33 abwärts – nach 600 Zeilen war Schluss, der
#     abgestürzte Faden (Faden 1, die Oberfläche) fehlte immer.
#   - Das Mixxx-Paket ist ohne Symbole gebaut („??“ statt Funktionsnamen). Die Symbole liegen getrennt im Release
#     (mixxx-2.6-…debug.xz, 12 MB) und wurden nie geladen.
#   - Das Speicherabbild (700 MB) auf die Karte zu schreiben dauert über eine Minute – so lange bleibt es still.
#   - Was Mixxx kurz vor dem Absturz im Ton-Faden falsch macht („QObject::killTimer: Timers cannot be stopped from
#     another thread“), sieht man im Abbild nicht mehr: das ist dann schon vorbei.
#
# Darum:
#   fs_symbole_holen      lädt die Symbole einmal im Hintergrund (nur wenn die Build-ID passt, nie im Auftritt)
#   fs_symbol_ordner      packt sie für gdb aus (Ordner nach Build-ID, gdb findet sie von selbst)
#   fs_kern_auswerten     Aufrufliste aus einem Speicherabbild: zuerst der abgestürzte Faden, dann der Rest
#   fs_unter_gdb          Während des Dauertests (oder mit der Datei $DATEN/.mixxx-gdb) läuft Mixxx unter gdb:
#                         kein Abbild nötig, der Absturz-Faden wird sofort mit Symbolen aufgeschrieben, und jede
#                         Meldung „Timers cannot be stopped from another thread“ bekommt die Aufrufliste des Fadens,
#                         der sie auslöst (genau das fehlte zur Ursache).
#   fs_rueckgabe          Rückgabewert von Mixxx aus dem gdb-Protokoll (wie ohne gdb: 139 = Speicherzugriffsfehler)
#   fs_gdb_bericht        der Teil des gdb-Protokolls, der in den Absturz-Bericht gehört
#
# Im Auftritts-Modus: kein gdb, kein Speicherabbild – Mixxx soll nach einem Absturz sofort wieder da sein.

FS_PREFIX="${ZS_M26_PREFIX:-/opt/mixxx-2.6}"
FS_URL="${ZS_M26_URL:-https://github.com/gansklebrig/zynsimple/releases/download/mixxx-2.6-fertig}"
FS_AUFTRITT="${ZS_AUFTRITT:-/zynthian/zynthian-my-data/auftritt-modus}"
FS_DAUERTEST="${ZS_DT_MARKE:-/run/zynsimple-dauertest.laeuft}"
FS_GDB="${ZS_GDB:-gdb}"

fs_auftritt() { [ -e "$FS_AUFTRITT" ]; }

fs_build_id() { sed -n 's/^build-id=//p' "$FS_PREFIX/stand.txt" 2>/dev/null | head -n1 | tr -cd '0-9a-f'; }

# Läuft der Dauertest gerade? (Marke jünger als 90 s – wie in dj-helfer.py)
fs_dauertest() {
  [ -f "$FS_DAUERTEST" ] || return 1
  local alter=$(( $(date +%s) - $(stat -c %Y "$FS_DAUERTEST" 2>/dev/null || echo 0) ))
  [ "$alter" -lt 90 ]
}

# Mixxx unter gdb starten? Nur mit gdb, nie im Auftritt; während des Dauertests oder auf Wunsch ($1 = Daten-Ordner)
fs_gdb_gewuenscht() {
  command -v "$FS_GDB" >/dev/null 2>&1 || return 1
  fs_auftritt && return 1
  [ -f "$1/.mixxx-gdb" ] && return 0
  fs_dauertest
}

# Symbole (getrennte Debug-Datei aus dem Release) einmal holen – klein (12 MB), im Hintergrund, mit niedriger Priorität.
# Abgelegt unter dem Namen der Build-ID, so kann nie eine falsche Datei zu einem anderen Paket passen.
fs_symbole_holen() {
  local ID; ID=$(fs_build_id)
  [ -n "$ID" ] || return 1
  local ZIEL="$FS_PREFIX/symbole/$ID.debug.xz"
  [ -s "$ZIEL" ] && return 0
  fs_auftritt && return 1
  mkdir -p "$FS_PREFIX/symbole" 2>/dev/null || return 1
  local SYS; SYS=$(sed -n 's/^system=//p' "$FS_PREFIX/stand.txt" 2>/dev/null | tr ' ' '-')
  [ -n "$SYS" ] || return 1
  # nur laden, wenn das Release noch genau dieses Paket ist (vorher und nachher prüfen)
  local OBEN; OBEN=$(curl -fsSL --connect-timeout 15 --max-time 30 "$FS_URL/stand.txt" 2>/dev/null | sed -n 's/^build-id=//p')
  [ "$OBEN" = "$ID" ] || return 1
  nice -n 15 curl -fsSL --connect-timeout 15 --max-time 600 -o "$ZIEL.teil" "$FS_URL/mixxx-$SYS.debug.xz" 2>/dev/null \
    || { rm -f "$ZIEL.teil"; return 1; }
  OBEN=$(curl -fsSL --connect-timeout 15 --max-time 30 "$FS_URL/stand.txt" 2>/dev/null | sed -n 's/^build-id=//p')
  if [ "$OBEN" = "$ID" ] && xz -t "$ZIEL.teil" 2>/dev/null; then
    mv "$ZIEL.teil" "$ZIEL"
    # alte Symbol-Dateien anderer Pakete weg
    find "$FS_PREFIX/symbole" -maxdepth 1 -name "*.debug.xz" ! -name "$ID.debug.xz" -delete 2>/dev/null
    return 0
  fi
  rm -f "$ZIEL.teil"; return 1
}

# Symbole für gdb auspacken: $1 = Arbeitsordner (dort, wo auch das Abbild liegt; wird danach gelöscht).
# Gibt den Ordner für „set debug-file-directory“ aus.
fs_symbol_ordner() {
  local ID; ID=$(fs_build_id)
  local XZ="$FS_PREFIX/symbole/$ID.debug.xz"
  [ -n "$ID" ] && [ -s "$XZ" ] || return 1
  local D="$1/symbole/.build-id/${ID:0:2}"
  mkdir -p "$D" 2>/dev/null || return 1
  if [ ! -s "$D/${ID:2}.debug" ]; then
    xz -dc "$XZ" > "$D/${ID:2}.debug" 2>/dev/null || { rm -f "$D/${ID:2}.debug"; return 1; }
  fi
  echo "$1/symbole"
}

# Register-Name des zweiten Arguments (für die Bedingung am Haltepunkt)
fs_arg2() { case "$(uname -m)" in aarch64|arm64) echo '$x1' ;; x86_64) echo '$rsi' ;; *) return 1 ;; esac; }

# gdb-Befehle für den Lauf unter gdb in Datei $1 schreiben ($2 = Symbol-Ordner oder leer)
fs_gdb_befehle() {
  local A; A=$(fs_arg2)
  {
    echo "set pagination off"
    echo "set confirm off"
    echo "set width 0"
    echo "set print thread-events off"
    echo "set print inferior-events off"
    echo "set print frame-arguments none"
    [ -n "$2" ] && echo "set debug-file-directory $2:/usr/lib/debug"
    # Mixxx soll Beenden-Signale ganz normal bekommen (Einstellungen speichern), gdb hält dafür nicht an
    for S in SIGPIPE SIGTERM SIGINT SIGHUP SIGUSR1 SIGUSR2 SIGALRM SIGCHLD SIGWINCH SIGCONT; do
      echo "handle $S nostop noprint pass"
    done
    # Mixxx' eigene Ausgabe nicht ins gdb-Protokoll (die steht ohnehin in mixxx.log)
    echo "set inferior-tty /dev/null"
    if [ -n "$A" ]; then
      # Haltepunkt: QMessageLogger::warning(const char*, ...) – nur bei „…: Timers cannot be stopped from another thread“
      # (QObject::killTimer: … bzw. QObject::~QObject: …). Nur einfache Vergleiche, damit nie ein Fehler in der
      # Bedingung Mixxx anhält.
      local M="((char*)$A)"
      echo "set breakpoint pending on"
      echo "break _ZNK14QMessageLogger7warningEPKcz if $A != 0 && $M[0] == 'Q' && $M[1] == 'O' && $M[7] == ':' && (($M[9] == 'k' && $M[20] == 'T' && $M[25] == 's') || ($M[9] == '~' && $M[19] == 'T' && $M[24] == 's'))"
      echo "commands"
      echo "silent"
      echo "printf \"ZS-WARNUNG %s\\n\", $M"
      echo "bt 30"
      echo "echo ZS-WARNUNG-ENDE\\n"
      echo "continue"
      echo "end"
    fi
  } > "$1"
}

# Mixxx unter gdb ausführen. $1 = gdb-Protokoll, $2 = Symbol-Ordner (oder leer), danach Programm + Argumente.
# Rückgabe wie ohne gdb (siehe fs_rueckgabe).
fs_unter_gdb() {
  local LOG="$1" SYM="$2"; shift 2
  local BEF="$LOG.befehle"
  fs_gdb_befehle "$BEF" "$SYM"
  "$FS_GDB" -q -batch -x "$BEF" \
    -ex "run" \
    -ex "echo ZS-ABSTURZ-FADEN\\n" -ex "bt 60" \
    -ex "echo ZS-REGISTER\\n" -ex "info registers pc sp" -ex "x/6i \$pc" \
    -ex "echo ZS-ALLE-FAEDEN\\n" -ex "thread apply all bt 15" \
    -ex "echo ZS-ENDE\\n" \
    --args "$@" > "$LOG" 2>&1
  rm -f "$BEF"
  fs_rueckgabe "$LOG"
}

# Rückgabewert aus dem gdb-Protokoll: „exited normally“ → 0, „exited with code 01“ (oktal) → 1,
# „received signal SIGSEGV“ → 139 usw. Unklar → 1.
fs_rueckgabe() {
  local L="$1" C S
  if grep -q "exited normally\]" "$L" 2>/dev/null; then return 0; fi
  C=$(grep -o "exited with code 0*[0-7]*\]" "$L" 2>/dev/null | tail -n1 | grep -o "[0-7]*\]" | tr -d ']')
  if [ -n "$C" ]; then return $(( 8#$C & 255 )); fi
  S=$(grep -o -E "(received|terminated with) signal SIG[A-Z0-9]+" "$L" 2>/dev/null | tail -n1 | awk '{print $NF}')
  case "$S" in
    SIGHUP) return 129 ;; SIGINT) return 130 ;; SIGQUIT) return 131 ;; SIGILL) return 132 ;; SIGTRAP) return 133 ;;
    SIGABRT) return 134 ;; SIGBUS) return 135 ;; SIGFPE) return 136 ;; SIGKILL) return 137 ;; SIGSEGV) return 139 ;;
    SIGTERM) return 143 ;;
  esac
  return 1
}

# Was aus dem gdb-Protokoll in den Bericht kommt: Signal, Absturz-Faden, Register, die letzten 3 Warn-Aufruflisten,
# alle Fäden (gekürzt). Höchstens $2 Zeilen (Standard 700).
fs_gdb_bericht() {
  local L="$1" N="${2:-700}"
  [ -s "$L" ] || return 1
  {
    grep -m1 -E "received signal|terminated with signal" "$L"
    awk '/^ZS-ABSTURZ-FADEN$/{a=1; print "--- abgestürzter Faden ---"; next} /^ZS-REGISTER$/{a=0} a' "$L" | head -n 70
    awk '/^ZS-REGISTER$/{a=1; print "--- Register ---"; next} /^ZS-ALLE-FAEDEN$/{a=0} a' "$L" | head -n 12
    local W; W=$(grep -c "^ZS-WARNUNG " "$L")
    if [ "${W:-0}" -gt 0 ]; then
      echo "--- „Timers cannot be stopped from another thread“: $W× – die letzten Aufruflisten ---"
      awk -v ab="$(( W > 3 ? W - 2 : 1 ))" '
        /^ZS-WARNUNG /{n++; drin=1}
        /^ZS-WARNUNG-ENDE$/{if (drin && n>=ab) print ""; drin=0; next}
        drin && n>=ab' "$L" | head -n 120
    fi
    echo "--- alle Fäden (je 15 Rahmen) ---"
    awk '/^ZS-ALLE-FAEDEN$/{a=1; next} /^ZS-ENDE$/{a=0} a' "$L"
  } | head -n "$N"
}

# Aufrufliste aus einem Speicherabbild. $1 = Programm, $2 = Abbild, $3 = Symbol-Ordner (oder leer).
# Reihenfolge so, dass das Wichtigste nie abgeschnitten wird: abgestürzter Faden → Register → alle Fäden → Bibliotheken.
fs_kern_auswerten() {
  local P="$1" K="$2" SYM="$3"
  local IEX=()
  [ -n "$SYM" ] && IEX=(-iex "set debug-file-directory $SYM:/usr/lib/debug")
  timeout "${ZS_GDB_ZEIT:-90}" nice -n 10 "$FS_GDB" -q -batch "${IEX[@]}" \
    -ex "set pagination off" -ex "set width 0" -ex "set print frame-arguments none" \
    -ex "echo --- abgestürzter Faden ---\\n" -ex "bt 60" \
    -ex "echo --- Register ---\\n" -ex "info registers pc sp" -ex "x/6i \$pc" \
    -ex "echo --- alle Fäden (je 15 Rahmen) ---\\n" -ex "thread apply all bt 15" \
    -ex "echo --- Bibliotheken ---\\n" -ex "info sharedlibrary" \
    "$P" "$K" 2>/dev/null \
    | grep -v -E "^\[New LWP|^warning: (Could not|Unable)" | head -n "${ZS_GDB_ZEILEN:-900}"
}

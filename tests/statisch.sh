#!/bin/bash
# Echte Fehler (unbekannte Namen, Syntax …) – harmlose Hinweise (ungenutzte Variablen/Importe) zählen nicht.
cd "$(dirname "$0")/.." || exit 1
FEHLER=$(python3 -m pyflakes zynsimple dj tests gemeinsam 2>&1 | grep -v "assigned to but never used\|imported but unused\|f-string is missing placeholders\|redefinition of unused\|unable to detect undefined names" )
for f in dj/*.sh gemeinsam/*.sh dj/zynsimple-dj dj/zynsimple-notfall install.sh uninstall.sh; do
  [ -f "$f" ] && { bash -n "$f" 2>&1 || FEHLER="$FEHLER
$f: Syntaxfehler"; }
done
# Oberflächen-Dateien (Tk-Hauptfaden): keine neuen blockierenden Aufrufe (Liste der bekannten: tests/blockier_erlaubt.txt)
BLOCK=$(python3 tests/blockier_pruefung.py 2>&1) || FEHLER="$FEHLER
$BLOCK"
[ -z "$FEHLER" ] && echo "$BLOCK"
if [ -n "$FEHLER" ]; then echo "$FEHLER"; exit 1; fi
echo "Code-Prüfung: alles sauber"

#!/bin/bash
# dj/zynsimple-din.sh: ttymidi läuft fürs Mischpult und ohne Vollbild-Programm; ist Tekk-Maschine/Barden Beats/DJ-Pult
# vorne, wird es angehalten (die Programme lesen die DIN-Buchse selbst). Mit einer systemctl-Attrappe.
set -u
HIER="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d)
cat > "$T/systemctl" <<'EOS'
#!/bin/bash
Z="$(dirname "$0")/aktiv"
touch "$Z"
case "$1" in
  is-active) shift; [ "$1" = "-q" ] && shift
             for u in "$@"; do grep -qx "$u" "$Z" && exit 0; done; exit 3 ;;
  stop) echo "stop $2" >> "$(dirname "$0")/log"; grep -vx "$2" "$Z" > "$Z.n"; mv "$Z.n" "$Z" ;;
  start) shift; [ "$1" = "--no-block" ] && shift; echo "start $1" >> "$(dirname "$0")/log"; echo "$1" >> "$Z" ;;
esac
EOS
chmod +x "$T/systemctl"
export ZS_SYSTEMCTL="$T/systemctl" ZS_JSON="$T/zynsimple.json"
fehler=0
pruef() { if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FEHLER $1 (ist: $2, soll: $3)"; fehler=$((fehler + 1)); fi; }
lauf() { bash "$HIER/dj/zynsimple-din.sh" einmal >/dev/null; }
tty() { grep -qx mod-ttymidi "$T/aktiv" && echo an || echo aus; }

printf 'zynthian\nmod-ttymidi\n' > "$T/aktiv"; lauf
pruef "Mischpult vorne: ttymidi läuft" "$(tty)" an
printf 'tekk-maschine\nmod-ttymidi\n' > "$T/aktiv"; lauf
pruef "Tekk-Maschine vorne: ttymidi angehalten" "$(tty)" aus
printf 'imres-buehne\nmod-ttymidi\n' > "$T/aktiv"; lauf
pruef "Barden Beats vorne: angehalten" "$(tty)" aus
printf 'zynsimple-dj\n' > "$T/aktiv"; lauf
pruef "DJ-Pult vorne: bleibt aus" "$(tty)" aus
printf 'bard-hero\n' > "$T/aktiv"; lauf
pruef "Bard Hero (braucht keine DIN): ttymidi wieder an" "$(tty)" an
printf 'tekk-maschine\nmod-ttymidi\n' > "$T/aktiv"; echo '{"din_uebernahme": false}' > "$T/zynsimple.json"; lauf
pruef "Übernahme abgeschaltet: ttymidi bleibt" "$(tty)" an
rm -f "$T/zynsimple.json"
printf 'zynthian\ntekk-maschine\n' > "$T/aktiv"; lauf
pruef "Mischpult geht vor (beim Wechsel beide kurz aktiv)" "$(tty)" an
bash -n "$HIER/dj/zynsimple-din.sh" || fehler=$((fehler + 1))
rm -rf "$T"
[ "$fehler" -eq 0 ] && echo "DIN-Übernahme-Test: alles in Ordnung"
exit "$fehler"

#!/bin/bash
# Prüft dj/mixxx26-holen.sh in einem Übungs-Ordner, ohne Internet und ohne apt: Das „fertige Paket“ liegt als Datei
# bereit (file://). Geprüft werden: sauberer Einbau, Aufräumen, Fortsetzen eines abgebrochenen Downloads, beschädigtes
# Paket, kein Netz, Auftritts-Modus, Fehlerbericht – und dass die Anzeige (dj.mixxx26_stand) alles richtig liest.
HIER="$(cd "$(dirname "$0")/.." && pwd)"
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT
FEHLER=0
pruef() { if eval "$2"; then echo "ok   $1"; else echo "FEHLER $1"; FEHLER=1; [ -f "$ZS_M26_LOG" ] && sed 's/^/       | /' "$ZS_M26_LOG" | tail -12; fi; }

# --- ein falsches „Release“ bauen: Paket, Prüfsumme, Paketliste, Stand
P=mixxx-2.6-probe-arm64.tar.xz
mkdir -p "$W/bau/mixxx-2.6/bin" "$W/bau/mixxx-2.6/share/mixxx" "$W/netz"
printf '#!/bin/sh\necho "Mixxx 2.6-probe"\n' > "$W/bau/mixxx-2.6/bin/mixxx"; chmod +x "$W/bau/mixxx-2.6/bin/mixxx"
head -c 300000 /dev/urandom > "$W/bau/mixxx-2.6/share/mixxx/fuellung"
tar -C "$W/bau" -cJf "$W/netz/$P" mixxx-2.6
sha256sum "$W/netz/$P" | cut -d' ' -f1 > "$W/netz/$P.sha256"
printf 'libqt6core6\nlibqt6sql6-sqlite\nBÖSE; rm -rf /\n' > "$W/netz/pakete.txt"
printf 'mixxx=abc\nversion=Mixxx 2.6-probe\nsystem=probe arm64\ngroesse=%s\n' "$(stat -c %s "$W/netz/$P")" > "$W/netz/stand.txt"

export ZS_DJ_DATEN="$W/dj" ZS_M26_PREFIX="$W/opt/mixxx-2.6" ZS_M26_LOG="$W/mixxx26.log" ZS_M26_ZW="$W/dj/.mixxx26-paket" \
       ZS_M26_QUELLE="$W/dj/.mixxx-quelle" ZS_M26_URL="file://$W/netz" ZS_M26_SPERRE="$W/sperre" ZS_AUFTRITT="$W/auftritt-modus" \
       ZS_M26_DIAG="$W/diagnose" ZS_M26_SYSTEM="probe arm64" ZS_M26_OHNE_APT=1 ZS_M26_TAKT=0.1
mkdir -p "$W/dj" "$W/opt"
lauf() { bash "$HIER/dj/mixxx26-holen.sh" >/dev/null 2>&1; }
stand() { python3 - "$1" <<EOF
import importlib.util, sys
spec = importlib.util.spec_from_file_location("zs_dj", "$HIER/zynsimple/dj.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
m.MIXXX26 = "$ZS_M26_PREFIX/bin/mixxx"
st = m.mixxx26_stand()
sys.exit(0 if eval(sys.argv[1], {"st": st}) else 1)
EOF
}

# 1) sauberer Einbau – alter Quellcode vom Selbstbau und die Installationsdatei verschwinden
mkdir -p "$ZS_M26_QUELLE/build"; touch "$ZS_M26_QUELLE/build/gross"
lauf
pruef "Einbau: Programm liegt am Ziel und startet" "[ \"\$('$ZS_M26_PREFIX/bin/mixxx')\" = 'Mixxx 2.6-probe' ]"
pruef "Einbau: Protokoll endet mit FERTIG" "tail -1 '$ZS_M26_LOG' | grep -q '^FERTIG Mixxx 2.6-probe'"
pruef "Einbau: Installationsdatei und alter Quellcode sind weg" "[ ! -e '$ZS_M26_ZW' ] && [ ! -e '$ZS_M26_QUELLE' ] && [ ! -e '$ZS_M26_PREFIX.neu' ] && [ ! -e '$ZS_M26_PREFIX.alt' ]"
pruef "Einbau: kein Fehlerbericht" "[ -z \"\$(ls '$W/diagnose' 2>/dev/null)\" ]"
pruef "Anzeige: fertig, Weg „fertig“, letzter Schritt" "stand 'st[\"fertig\"] and st[\"weg\"] == \"fertig\" and st[\"fehler\"] is None and st[\"schritt\"] == len(st[\"schritte\"]) - 1'"
pruef "Paketliste: nur ordentliche Namen gehen an apt" "! grep -q 'rm -rf' <<< \"\$(grep -E '^[a-z0-9][a-z0-9.+-]+\$' '$W/netz/pakete.txt')\""

# 2) abgebrochener Download wird fortgesetzt (die erste Hälfte liegt schon da)
rm -rf "$ZS_M26_PREFIX"; mkdir -p "$ZS_M26_ZW"
head -c 150000 "$W/netz/$P" > "$ZS_M26_ZW/$P.teil"; cp "$W/netz/$P.sha256" "$ZS_M26_ZW/teil.sha256"
lauf
pruef "Fortsetzen: Einbau gelingt" "[ -x '$ZS_M26_PREFIX/bin/mixxx' ]"
pruef "Fortsetzen: im Protokoll vermerkt" "grep -q 'Abgebrochener Download wird fortgesetzt' '$ZS_M26_LOG'"

# 3) Rest eines ANDEREN (älteren) Pakets wird verworfen, nicht angestückelt
rm -rf "$ZS_M26_PREFIX"; mkdir -p "$ZS_M26_ZW"
head -c 150000 /dev/urandom > "$ZS_M26_ZW/$P.teil"; echo alt > "$ZS_M26_ZW/teil.sha256"
lauf
pruef "Alter Rest: verworfen, Einbau gelingt trotzdem" "[ -x '$ZS_M26_PREFIX/bin/mixxx' ] && ! grep -q 'fortgesetzt' '$ZS_M26_LOG'"

# 4) beschädigtes Paket: Fehler mit Bericht, die alte Fassung bleibt stehen
cp "$W/netz/$P" "$W/netz/$P.gut"; head -c 200000 /dev/urandom > "$W/netz/$P"
lauf
pruef "Beschädigt: Fehler gemeldet" "grep -q '^FEHLER Das geladene Paket ist beschädigt' '$ZS_M26_LOG'"
pruef "Beschädigt: bisheriges Mixxx 2.6 bleibt" "[ -x '$ZS_M26_PREFIX/bin/mixxx' ]"
pruef "Beschädigt: Bericht im Diagnose-Ordner" "ls '$W/diagnose'/mixxx26-fehler-*.txt >/dev/null 2>&1"
pruef "Anzeige: Fehler steht da" "stand '\"beschädigt\" in (st[\"fehler\"] or \"\") and not st[\"laeuft\"]'"
mv "$W/netz/$P.gut" "$W/netz/$P"

# 5) kein Netz
rm -rf "$W/diagnose"
ZS_M26_URL="http://127.0.0.1:9/nichts" lauf
pruef "Kein Netz: klare Meldung" "grep -q '^FEHLER Kein Internet oder GitHub nicht erreichbar' '$ZS_M26_LOG'"

# 6) Auftritts-Modus: nichts wird geladen
touch "$W/auftritt-modus"; rm -rf "$ZS_M26_ZW"
lauf
pruef "Auftritts-Modus: abgelehnt, nichts geladen" "grep -q '^FEHLER Auftritts-Modus' '$ZS_M26_LOG' && [ ! -e '$ZS_M26_ZW' ]"
rm -f "$W/auftritt-modus"

# 7) Anzeige liest den Selbstbau-Weg (Fehlerzeile + Grund) richtig
printf 'START\nWEG fertig\nPHASE f-suchen\nHINWEIS Kein fertiges Paket für dieses System (bookworm aarch64)\nWEG bauen\nPHASE platz\nPHASE quelle\nPHASE pakete\nPHASE konfigurieren\nPHASE bauen\n[ 41%%] Building CXX object CMakeFiles/mixxx-lib.dir/src/a.cpp.o\nFEHLER Bau abgebrochen\nGRUND src/a.cpp:3: error: kaputt\n' > "$ZS_M26_LOG"
pruef "Anzeige Selbstbau: Schritt Kompilieren, 41 %, Fehler und Grund" "stand 'st[\"weg\"] == \"bauen\" and st[\"schritte\"][st[\"schritt\"]][0] == \"Kompilieren\" and abs(st[\"teil\"] - 0.41) < 0.01 and st[\"fehler\"] == \"Bau abgebrochen\" and \"kaputt\" in st[\"grund\"]'"
printf 'START\nWEG fertig\nPHASE f-suchen\nPHASE f-laden\nLADEN 50 30 60\n' > "$ZS_M26_LOG"
pruef "Anzeige Laden: 30 von 60 MB" "stand 'st[\"schritte\"][st[\"schritt\"]][0] == \"Laden\" and st[\"teil\"] == 0.5 and st[\"detail\"] == \"30 von 60 MB\"'"

[ "$FEHLER" = 0 ] && echo "Mixxx-2.6-Einbau: alles in Ordnung"
exit $FEHLER
